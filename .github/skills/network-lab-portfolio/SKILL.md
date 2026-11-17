---
name: network-lab-portfolio
description: "Use when working through the JBL physical and logical network infrastructure lab, Section 1, workstation IP configuration, ARP, Quagga, pfSense, or building a learning portfolio from observed lab evidence."
---

# Network lab and learning portfolio

## Procedure

1. Read the shared lab introduction and current section in the browser. Follow
   the instructor's order. Navigate guide pages without marking work complete.
2. Work only within the supplied virtual lab. The portfolio builder runs
   locally and never connects to routers or executes commands in the VM.
3. Explain one step, let the student perform it, and inspect the actual output.
   Start Section 1 by opening Network Documentation, then run `ipconfig` on
   vWorkstation. Identify the Student adapter, its IPv4 address, subnet mask and
   default gateway. Do not substitute addresses shown in guide illustrations.
4. Save the required screenshot using the lab's capture control. Link an
   exported screenshot or command-output file in the local learning record.
   Do not store login passwords, session cookies or launch tokens.
5. Continue with `arp`, `arp -a`, and the guide's gateway connectivity check.
   Distinguish an observed neighbor mapping from a configured interface or route.
   A missing ARP entry alone is not proof that a device is down.
6. Read the next guide instructions before choosing PuTTY connection settings
   or Quagga/pfSense commands. Keep TELNET use inside the teaching lab; prefer
   SSH for operational deployments. Record actual interface and route output.
7. Record observations, evidence paths, troubleshooting and the student's
   explanation separately. Leave tasks pending until evidence is supplied.
   Keep assistant suggestions distinct from the student's explanation.
8. Build a new offline HTML learning portfolio with the linked script. Review
   it with the student. Do not submit, publish, mark LMS steps complete or
   overwrite earlier evidence automatically.

## Resources

- [Working learning record](../../../cybersecurity/lecture-tools-and-coursework/labs/network-infrastructure/learning-record.json)
- [Local portfolio builder](../../../cybersecurity/lecture-tools-and-coursework/scripts/build-lab-portfolio.mjs)
- [Lab evidence record tool](../../../cybersecurity/lecture-tools-and-coursework/scripts/lab-record.mjs) — validate a `lab-evidence-record` JSON and export raw data (JSON/CSV with per-item status, timestamps and evidence hashes)
- [Toolkit usage](../../../cybersecurity/lecture-tools-and-coursework/README.md)

From the lecture-tools-and-coursework directory:

```sh
npm run portfolio:lab -- \
  --record labs/network-infrastructure/learning-record.json \
  --out /path/to/new-lab-portfolio
npm run lab:record -- export \
  --record courses/networking/week-04/lab-04-record.json \
  --out /path/to/new-raw-output
```
