# Week 4 Pre-Lab Study Guide

Assistant-authored preparation for the displayed CYBR-5010 Week 4 materials.
This is not the lab manual or an instructor answer key. The student supplied
the Lab 4 Sections 1-3 screenshot requirements and rubric; the step-by-step
procedure, full topology, device versions, expected values and actual outputs
remain `NOT_SUPPLIED`. See the separate [Lab 4 preparation worksheet](./lab-04-preparation.md)
and its [source record](./lab-04-source-record.json), plus the
[Lab 4-to-essay runbook](./lab-and-research-runbook.md).

## What to be ready to explain

The supplied 55-slide deck groups the week into Chapter 7, Layer 2 Networking,
and Chapter 8, Layer 3 Networking. The titles below are from the deck; the
licensed ebook chapters were not available for a full review in this session.

1. **Layer 2 purpose and evidence:** explain local frame delivery, switching
   and MAC learning. Distinguish a MAC forwarding table from an IP routing
   table.
2. **Segmentation:** distinguish VLAN membership, broadcast domains, IP
   prefixes and inter-VLAN routing. A VLAN alone is not encryption or proof of
   an enforced security boundary.
3. **Media and redundancy:** explain shared-medium CSMA/CD in its half-duplex
   context; compare loop prevention (STP/RSTP/MSTP) with a configured link
   aggregation group. Do not infer fixed recovery times or full-path resilience
   from a protocol name or a second cable.
4. **Layer 3 forwarding:** decide whether a destination is on-link, identify
   the gateway when it is remote, and trace route match, next hop and egress.
5. **Routing:** distinguish a static route from a dynamically learned route;
   compare link-state, distance-vector and inter-domain routing without
   treating every metric as directly comparable.
6. **Traffic policy:** explain how an ACL is attached and evaluated on the
   actual platform. A rule result at one point does not establish end-to-end
   application access.
7. **Resilience:** match the failure to the relevant layer and mechanism;
   identify shared power, device, conduit or upstream dependencies.

Use the [Week 4 study guide](./notes.md) for source-linked explanations and
decision trees. It is an original synthesis, not ebook or slide text.

### Additional deck review

- Compare flat, hierarchical and collapsed backbone diagrams by their
  aggregation points, failure dependencies and stated business requirements;
  do not infer a best design from the label alone.
- Explain the role of Power over Ethernet in the presented designs, then check
  the actual device and power-budget documentation before making hardware
  claims.
- Distinguish a **routed protocol** that carries network data from a
  **routing protocol** that exchanges route information. Review route-table
  fields, metric limits, convergence and load balancing with the source-linked
  explanations in the main guide.
- For a SOHO, SMB or enterprise scenario, name the requirement first
  (connectivity, segmentation, capacity, manageability or resilience), then
  identify what evidence would justify a design choice.

## What the demonstration indexes suggest

These are navigation estimates from machine-derived Panopto index entries, not
verified procedures. Device names, addresses, commands and exact states are
recognition-sensitive; confirm them against the normal player and actual lab
sheet before acting.

- **Lab 4, Section 1:** workstation/gateway checks (about 00:00-02:00),
  switch/spanning-tree state inspection (about 02:00-11:00), and an
  instructor-controlled path failure/recovery observation (about 11:00-20:40).
- **Lab 5, Section 1:** indexed OCR suggests a dynamic-routing demonstration.
  The speech index moves from a host/gateway baseline (about 00:00-02:00) to
  RIP version 2 configuration and route checks (about 02:00-13:00), then
  repeats checks on additional routers (from about 13:00 onward).

Use the indexes as topic maps, not instructions. No command, address, topology
or expected result from either recording substitutes for the supplied lab
instructions. Search counts, interrupted-attempt limits and access restrictions
are recorded in [source-record.json](./source-record.json).

## Retrieval practice

Try each prompt from memory, then check the guide and the cited course source.
Record your answer and any correction separately; no official answers were
provided.

- A host has an IP prefix and a destination address. What evidence decides
  whether it sends a frame to the destination or to its gateway?
- What can a switch learn from a frame, and what cannot a MAC table establish
  about a person or application?
- Which facts would you check before concluding that two ports form a working
  VLAN trunk or link aggregation group?
- Why can redundant Layer 2 links require loop prevention?
- What does longest-prefix matching decide, and what still must work after a
  route is selected?
- What packet fields, interface, direction and rule order are needed to explain
  an ACL observation?
- Is the failure a member link, Layer 2 loop, routed path, first-hop gateway,
  power source or shared dependency? What observation would distinguish them?

## Pre-lab readiness record

Complete only from the actual course instructions and lab environment.

| Item | Status / evidence |
|---|---|
| Lab 4 screenshot deliverables and rubric | Supplied in chat; official LMS copy not independently checked |
| Full procedure, task/page order and starting state | `NOT_SUPPLIED` |
| Cloud Labs environment named; session access and starting configuration | `NOT_RECORDED` |
| Topology and device/software versions | `NOT_SUPPLIED`; interface labels `br0`, `ens224`, `ens256`, Switch1-3 appear in supplied requirements |
| Screenshot targets | 13 supplied; command sequence and expected values remain `NOT_SUPPLIED` |
| Allowed changes, reset/cleanup procedure and stop conditions | `NOT_SUPPLIED` |
| Student's pre-lab questions or uncertain terms | Add in the student's own words |

Do not scan a school or public network, change a real device, or improvise a
failure test. Follow the supplied isolated-lab instructions once available.

## Evidence plan for the demonstration and lab

Keep the original source separate from derived transcripts, OCR, explanations
and student notes. For each item, record its relative path, source/time locator,
SHA-256 when retained, collector, status and review note.

| Evidence stream | Capture and use |
|---|---|
| Instructor slide deck | Keep the supplied original outside this repository unless its primary license permits redistribution; use attributed original notes and record its hash. |
| Panopto video/audio | Use ordinary player access only. Save full media only when a normal authorized download control is offered and the size budget permits it. |
| Whisper transcript | Run locally on an authorized local media file with an available local model; preserve the raw transcript and label it machine-generated. A successful write does not establish accuracy. |
| Screen captures / UI workflow | Preserve the original image, timestamp and visible state. Add a separate human description rather than editing the image. |
| Commands and output | Capture exact commands and output from the assigned lab only; redact passwords, tokens and unrelated personal data. |
| Decisions | Record the task/evidence considered, the decision actually made, alternatives considered visibly, and the next observed result. Do not record or infer hidden model reasoning. |
| Human and assisted work | Keep the student's actions, assistant suggestions, student choice, actual execution and observed outcome distinct. The assistant does not perform lab actions or mark work complete. |

For each step, use:

| Field | Entry |
|---|---|
| Task / source instruction | Exact lab ID and page or step |
| Before-state | Observed configuration or screenshot; unknown values stay `NOT_SUPPLIED` |
| Human action / assistant suggestion | Separate concise entries |
| Student decision and reason | Student-authored; `NOT_RECORDED` until supplied |
| Action actually performed | Exact action/command and time |
| Output / after-state | Exact evidence path and timestamp |
| Interpretation / alternative | Explain separately from the observation |
| Review | `PENDING`, `HUMAN_REVIEWED` or `NOT_VERIFIED`, reviewer/date |

## After the lab: turn evidence into learning

For each observed task, reconstruct the process without inventing steps:

1. Start with the actual objective and prerequisite from the lab sheet.
2. Identify the networking concept and relevant layer.
3. Cite the before-state, action and after-state evidence.
4. Explain the decision that connected the observation to the next step.
5. Compare expected and actual behavior; keep discrepancies visible.
6. Add a failure branch only when the lab or evidence supports it. Otherwise
   mark the branch `NOT_OBSERVED`.
7. Write a new study explanation and application example in original wording.
8. Have the student review the exact source and preview; preserve corrections
   separately from the original capture and assistant draft.

The two Panopto items are demonstration recordings, not verified lab
instructions. Their player/caption/media access, transcript coverage and human
review status are recorded in [source-record.json](./source-record.json).
