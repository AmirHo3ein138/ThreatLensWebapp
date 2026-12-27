# ThreatLens Webapp

ThreatLens is a Persian-language web application for investigating indicators of compromise (IOCs). It brings threat intelligence from multiple sources into one report and shows how each source contributed to the assessment.

## Why we built it

A single alert can send a Security Operations Center (SOC) analyst to several portals to look up the same IP address, compare conflicting results and check who owns the network. When a teammate investigates the same indicator, the team may repeat that work and consume more of its API quota.

ThreatLens began as a Python script to automate those checks. Our Software Design course project brings that workflow to the browser so analysts can review the evidence, recognize their own infrastructure and revisit past investigations.

## Intended users

SOC analysts and incident responders can use ThreatLens to triage alerts and document findings. Cybersecurity students can use it to explore how evidence quality, source coverage and network ownership affect an investigation.

## Key features

- Search IPv4 and IPv6 addresses, domains, URLs and file hashes across seven supported threat intelligence services.
- Review source verdicts, missing evidence, network context and the reasoning behind an evidence score.
- Define personal network and cloud ranges alongside published provider ranges.
- Reuse eligible results across accounts for 24 hours while keeping personal labels, notes and search history private.
- Reopen previous reports and export them as JSON or plain text.
- Guests can run up to three searches per browser and per source IP. Sign in to continue once either limit is reached.

## Project scope and long-term goal

The current student prototype runs on a local computer. Our long-term goal is to turn ThreatLens into a locally developed IOC search engine for private cybersecurity companies and public-sector security teams.

## Team

- Amin Sharifi
- Amirala Banagozar
- Amirhossein Mousavi
- Erfan Saraei
- Mohammad Azizian
- Rasool Rajabi
