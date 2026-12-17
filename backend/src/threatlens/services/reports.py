"""Reuse sanitized web evidence for 24 hours, then apply the requesting account's policy."""

import hashlib
import ipaddress
import json
from urllib.parse import urlsplit

from threatlens.core.assessment import recommend
from threatlens.core.config import VERSION
from threatlens.core.detector import IOCType
from threatlens.core.models import ScanReport, Verdict
from threatlens.core.storage import Cache
from threatlens.db.inputs import matching_rules

REPORT_TTL = 24 * 60 * 60


def target_address(ioc, kind):
    if kind in (IOCType.IPV4, IOCType.IPV6):
        return ipaddress.ip_address(ioc)
    if kind == IOCType.URL:
        try:
            return ipaddress.ip_address(urlsplit(ioc).hostname)
        except ValueError:
            pass
    return None


def attach_rules(report, matches):
    """Personalize a fresh instance only after caching the provider response."""
    context = report.context
    assets = [rule for rule in matches if rule["kind"] != "cloud"]
    clouds = [rule for rule in matches if rule["kind"] == "cloud"]
    if assets:
        rule = assets[0]
        if context.organization:
            context.metadata["site_organization"] = context.organization
        context.organization = {
            "label": rule["label"],
            "cidr": rule["value"],
            "kind": rule["kind"],
            "notes": rule["notes"],
            "protect": rule["protect"],
            "external_lookup": rule["external_lookup"],
        }
        context.country_code = rule["country_code"] or context.country_code
        context.isp = rule["isp"] or context.isp
    if clouds:
        context.metadata["personal_clouds"] = [
            {"label": r["label"], "cidr": r["value"], "notes": r["notes"]} for r in clouds
        ]
        for rule in clouds:
            # Keep custom labels distinct from trusted, automatic feed matches.
            context.infrastructure.append("Custom: " + rule["label"])
    if matches:
        context.protected |= any(rule["protect"] for rule in matches)
        assessment = report.assessment
        assessment.recommendations = recommend(
            assessment.verdict, context, report.ioc_type in {"MD5", "SHA1", "SHA256"}
        )
        if assessment.coverage["errors"] or assessment.coverage["skipped"]:
            assessment.recommendations.append(
                "Coverage is incomplete. Check skipped or failed sources before deciding."
            )
    return report


class Reports:
    def __init__(self, config, scanner, history):
        self.history = history
        self.scanner = scanner
        self.cache = Cache(config.data_dir, not config.no_cache)
        # Site-wide policy and provider configuration affect collection. Personal
        # labels, usernames, session IDs and private notes never enter this store.
        scope = {
            "engine": VERSION,
            "keys": sorted(k for k, v in config.keys.items() if v),
            "whois": bool(config.whois_api_key),
            "enrichment": config.enrichment,
            "offline": config.offline,
            "policy": hashlib.sha256(config.org_file.read_bytes()).hexdigest()
            if config.org_file
            else None,
        }
        self.namespace = (
            "web-evidence-v1:"
            + hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
        )

    def lookup(self, ioc, kind, user_id):
        address = target_address(ioc, kind)
        matches = matching_rules(self.history, user_id, address)
        local_only = any(not rule["external_lookup"] for rule in matches)
        if address and address.version == 4:
            for rule in matches:
                network = ipaddress.ip_network(rule["value"])
                if (
                    rule["kind"] != "cloud"
                    and network.prefixlen <= 30
                    and address == network.broadcast_address
                ):
                    local_only = True
        # Enforce personal restrictions before collection or reading shared evidence.
        if local_only:
            return attach_rules(self.scanner.scan(ioc, local_only=True), matches)

        key = kind.value + ":" + ioc
        cached = self.cache.get(self.namespace, key)
        if cached:
            try:
                report = ScanReport.from_dict(cached["value"])
                if report.ioc == ioc and report.ioc_type == kind.value:
                    report.reused = True
                    return attach_rules(report, matches)
            except (ValueError, KeyError, TypeError, AttributeError):
                pass

        # A single worker serializes misses for simultaneous submissions. The
        # daily CLI journal is deliberately excluded from this rolling window.
        report = self.scanner.scan(ioc)
        if (
            not any(result.verdict == Verdict.ERROR for result in report.results)
            or report.assessment.coverage["successful"]
        ):
            self.cache.put(self.namespace, key, report.to_dict(), REPORT_TTL)
        return attach_rules(report, matches)
