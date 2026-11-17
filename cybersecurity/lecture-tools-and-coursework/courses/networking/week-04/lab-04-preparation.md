# Lab 4 Preparation: Layer 2 Network and Spanning Tree

Assistant-authored preparation from the Lab 4 assignment text supplied by the
student on 2026-11-15. It is an evidence checklist and study worksheet, not the
publisher's lab manual, a command guide, an answer key, or a record of completed
work. The [source record](./lab-04-source-record.json) distinguishes supplied
requirements from what remains unavailable.

The assignment names the Jones & Bartlett Cloud Labs tool and requires a
Lab 4 Deliverables PDF. No lab session, screenshot, command output, PDF export,
or upload has been performed or recorded here. Capture evidence yourself in
the assigned Cloud Labs environment; keep the original screenshots unchanged.

## Preparation

Review the original [Week 4 study guide](./notes.md), especially its section on
STP/RSTP/MSTP. Use the source-linked explanations there for background; use
the lab's actual instructions and observed output for platform-specific details.
The complete ebook chapter was not captured or reviewed. No command sequence,
expected numeric value, topology, or device configuration is inferred here.

Before beginning, confirm the assigned Cloud Labs session, starting state,
required step order, allowed changes, and reset instructions from the course
materials. If those instructions are not available in the lab, stop and ask the
instructor rather than guessing.

## Required evidence checklist

Take every screenshot in the Jones & Bartlett Cloud Labs tool. The suggested
filenames below are local organization only; they are not screenshots and no
evidence file exists until you capture it.

| ID | Assignment evidence to capture | Suggested filename | Status |
|---|---|---|---|
| 1.1 | ICMP echo replies for `172.30.0.254` | `section-1-01-icmp.png` | `PENDING` |
| 1.2 | Switch2 output showing the requested Bridge ID and designated-root values | `section-1-02-switch2-bridge-root.png` | `PENDING` |
| 1.3 | Switch3 output showing all three ports in forwarding mode | `section-1-03-switch3-forwarding.png` | `PENDING` |
| 1.4 | Ping statistics with the number of packets lost | `section-1-04-ping-loss.png` | `PENDING` |
| 1.5 | `ens256` shown in the disabled state | `section-1-05-ens256-disabled.png` | `PENDING` |
| 1.6 | `ens256` shown back in the forwarding state | `section-1-06-ens256-forwarding.png` | `PENDING` |
| 2.1 | Switch1's known MAC addresses | `section-2-01-switch1-mac-addresses.png` | `PENDING` |
| 2.2 | Switch2 `br0` current Forward Delay value | `section-2-02-forward-delay-before.png` | `PENDING` |
| 2.3 | First ping test's packet-loss count | `section-2-03-first-ping-loss.png` | `PENDING` |
| 2.4 | New Forward Delay value on `br0` | `section-2-04-forward-delay-after.png` | `PENDING` |
| 2.5 | Second ping test's packet-loss count | `section-2-05-second-ping-loss.png` | `PENDING` |
| 3.1 | `showstp` output showing the new path cost on `ens224` | `section-3-01-ens224-path-cost.png` | `PENDING` |
| 3.2 | `showstp` output showing the new Bridge ID value | `section-3-02-new-bridge-id.png` | `PENDING` |

For each capture, record the actual Cloud Labs step, timestamp, screenshot path,
and what the output visibly says. Keep observed values separate from your
interpretation. Do not substitute a typed summary for a required screenshot or
fill in a value that was not observed.

The same 13 captures are seeded in the machine-readable
[lab-04-record.json](./lab-04-record.json). From the toolkit directory, run
`npm run lab:record -- validate --record courses/networking/week-04/lab-04-record.json`
after editing it, and
`npm run lab:record -- export --record ... --out NEW_DIR` to produce raw
JSON/CSV data with per-item status, capture times and evidence-file hashes.
A validated record is well-formed; it is not proof the lab was performed.

| Evidence ID | Step/page | Capture time | Screenshot path | Observation / interpretation | Review |
|---|---|---|---|---|---|
| | | | | | `PENDING` |
| | | | | | `PENDING` |
| | | | | | `PENDING` |
| | | | | | `PENDING` |

## Section 3 analysis worksheet

Answer from the lab's actual instructions and your screenshots. Cite evidence
IDs above; if a result is absent or unclear, write `NOT_OBSERVED` and explain
what would be needed to verify it.

1. What do the recorded Switch2 Bridge ID and designated-root values show?
   Which screenshot supports your interpretation?
2. Which Switch3 ports are shown forwarding? What does the screenshot establish,
   and what topology details would still be needed to explain why?
3. Compare the observed ping-loss counts with the observed port states. Which
   changes occurred before each measurement? Do not claim causation from timing
   alone.
4. Record the original and new `br0` Forward Delay values. What changed in your
   observed output, and how does the assigned chapter or lecture explain the
   setting? Cite the course source you actually reviewed.
5. What path-cost value is shown for `ens224` after the challenge change? Explain
   its significance using the course source and actual output, not an assumed
   route or hidden configuration.
6. What new Bridge ID is shown in Section 3? Describe the observed difference
   and connect it to the relevant course concept without inventing the resulting
   topology.

## Submission and course-work status

- Check that all 13 required captures are present and readable in the
  Jones & Bartlett Lab 4 Deliverables PDF.
- Follow the course's actual upload instructions. The PDF has not been created
  or uploaded by this preparation guide.
- The supplied rubric assigns 30 points to accuracy, 15 to Section 3 analysis,
  and 5 to timeliness. The due date and submission destination are
  `NOT_SUPPLIED`; confirm them in the course system.
- Lab 5 is the second lab and is `NOT_SUPPLIED`.
- The small research essay that follows the labs is `NOT_SUPPLIED`; its prompt,
  length, citation rules, and due date are unknown.

Do not mark any item complete until the corresponding source-bound evidence has
been captured and reviewed by the student.
