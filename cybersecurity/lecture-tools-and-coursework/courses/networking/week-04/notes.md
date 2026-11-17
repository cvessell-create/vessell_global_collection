# Networking - Week 4 Study Guide

Assistant-authored, updateable study synthesis for the displayed **CYBR-5010 /
Week 4** lecture and supplied slide deck. The official syllabus, assignment,
lab instructions, equipment, and instructor answer key were not supplied. The
deck labels Chapters 7 and 8 as Layer 2 and Layer 3 Networking; the licensed
ebook chapters were not available for full review in this session.

This guide is written in Markdown so later course captures and student-reviewed
lab observations can be added without replacing the preserved source files.
It is an original coursework derivative, not a relicensing of the recording,
publisher slides, OCR, or third-party standards. No license for those materials
is asserted here. See the [pre-lab guide](./prelab.md) for retrieval practice,
the evidence plan, and a step-by-step record template.

## Evidence and how to use this guide

- The local Panopto speech and OCR captures are machine-derived, incomplete,
  and not audio-verified. Their measurements and limits are in the
  [source record](./source-record.json); raw text and search responses are not
  included in the repository because redistribution rights were not verified.
- The owner-supplied Week 4 slide deck was inspected locally (55 slides);
  its hash and source-handling decision are in the [source record](./source-record.json).
  The original deck stays outside this repository because a primary
  redistribution grant was not opened.
- The Lab 4 demonstration search returned 155 machine-speech and 105 other
  index events in 513 requests. Coverage and wording are unverified; raw
  results are not retained here because redistribution rights were not
  independently established. The [source record](./source-record.json) keeps
  the measured scope and access limits.
- The Lab 5 demonstration search returned 229 machine-speech and 95 other
  index events in 648 requests. One interrupted attempt has no saved request
  count but was capped at 1,200; confirmed search-CLI requests total 1,161,
  with a worst-case cap total of 2,361/2,500. Browser-page subrequests were not
  counted. Neither index is complete or human-verified; raw results are not
  retained here because redistribution rights were not independently
  established.
- [Source record](./source-record.json) records the source lineage, opened
  primary references, search scope, and unresolved checks.

Use the lesson map to find a passage, then compare key wording with the recording
and slide at that time. Treat apparent recognition errors as questions to
resolve, not as words to memorize or corrections already verified.

## How this week connects to earlier coursework

| Prior study | Apply it here |
|---|---|
| [Week 1: models, topology, switching and routing](../week-01/notes.md) | Keep OSI-layer vocabulary consistent; distinguish a switch's link forwarding from a router's IP forwarding. |
| [Week 2: physical/data link, IP and transport](../week-02/notes.md) | Trace signal → Ethernet frame → IP packet → transport data; consider medium, duplex, addressing, and prefix. |
| [Week 3: TCP and UDP](../week-03/notes.md) | An ACL rule may match protocol/ports as well as addresses; filtering does not itself provide reliable delivery or encryption. |
| [Book topic guide](../book-guide/notes.md) | A network path carries application exchanges; a reachable service is not by itself authenticated or authorized. |

These are connections among assistant-generated course notes, not proof that
the instructor used exactly this sequence or terminology.

## Lecture map

| Approximate time | Topic |
|---|---|
| 00:00-00:44 | Objectives: Layer 2 connectivity, segmentation, devices, redundancy, Layer 3 routing and ACLs |
| 00:45-04:55 | Layer 2 LANs, Ethernet frames, wiring, VLANs and router interconnection |
| 05:00-09:35 | Redundancy, bridges, spanning tree, RSTP and MSTP |
| 09:37-16:56 | VLAN tagging/trunks, link aggregation, backbone designs, PoE and organization examples |
| 16:57-23:30 | Layer 3 forwarding, routing tables, static/dynamic routes, metrics, ACLs |
| 23:31-28:25 | Link-state and distance-vector concepts, RIP, OSPF, EIGRP and BGP |
| 28:26-33:37 | Layer 3 resilience, alternate paths, first-hop redundancy and review |

Times are navigation aids derived from indexed speech/OCR, not a verified
chapter timeline.

## 1. Layer 2: local delivery and Ethernet

Layer 2 delivers frames across a local link. An Ethernet switch learns source
MAC addresses on ports, then uses its forwarding information to send known
unicast frames toward the appropriate port. Broadcast and unknown-destination
handling is scoped by the Layer 2 domain/VLAN. A MAC address is a forwarding
identifier, not proof of a person's identity or an application's trustworthiness.

An Ethernet frame carries link-layer addressing and payload. The IP packet
inside it serves a different addressing and forwarding purpose. At a routed
hop, the outgoing link frame is constructed for that next link; do not treat
the Ethernet source/destination pair as the end-to-end route.

### Collision-domain distinction

The lecture's collision-detection objective is best understood in the context
of shared, half-duplex Ethernet. CSMA/CD arbitrates access to a shared medium.
In full-duplex Ethernet, collision detection is disabled; Cisco's collision
guide explicitly limits its collision discussion to half-duplex. On a
full-duplex switch port, a growing collision counter is therefore a reason to
check the interface mode, device counters and link partner, not to assume a
normal shared-medium collision.

Do not memorize a single collision-domain count without the topology and duplex
state. A switch separates collision behavior per link, while VLANs and Layer 3
interfaces determine other broadcast/routing boundaries.

## 2. VLANs, access links and trunks

A VLAN is a logical Layer 2 segment. A switch access port normally associates
an endpoint link with a configured VLAN; a trunk can carry traffic for multiple
VLANs over one link using VLAN identification. IEEE 802.1Q is the commonly
used VLAN tagging standard. Exact access/trunk behavior, native/untagged VLAN
handling, defaults and negotiation are implementation-specific—verify both
ends and the actual lab platform.

Reason about these separately:

- **VLAN membership:** which Layer 2 segment a frame belongs to.
- **IP subnet:** which IP prefix hosts use and which destinations they consider
  on-link.
- **Inter-VLAN routing:** a Layer 3 forwarding path between IP networks.
- **Access policy:** which flows are allowed at a particular enforcement point.

A VLAN is not encryption, authentication, or an ACL. Two different VLANs are
not automatically allowed to communicate; conversely, the word “segmented”
alone does not prove a security boundary is correctly enforced.

**Applied check:** if one endpoint cannot reach another, first confirm the
intended port/VLAN and link state, then check whether the destination is
on-link or requires a Layer 3 gateway. For a trunk, verify the VLAN exists and
is permitted at each relevant end. Record evidence before changing the lab.

## 3. Redundant Layer 2 paths: STP, RSTP and MSTP

Redundant physical links can create a Layer 2 loop. A loop can cause repeated
frames, unstable MAC learning and broadcast amplification. Spanning Tree
protocols construct a loop-free active topology while leaving suitable
redundant paths available for failover. A root bridge is elected; ports receive
roles/states based on the chosen topology, and some redundant paths do not
forward ordinary data while the topology is stable.

RSTP improves convergence behavior relative to classic STP, but a specific
recovery time is not guaranteed by the protocol name alone. It depends on
configuration, topology, platform and failure. MSTP lets groups of VLANs share
spanning-tree instances; it does not mean each VLAN has a wholly independent
physical network.

**Do not disable loop prevention or add links to a live network as a “test.”**
In the assigned isolated lab, follow only the supplied lab instructions and
record the expected root, port roles, blocked/alternate links and observed
change after the authorized failure scenario.

## 4. Link aggregation and physical resilience

IEEE 802.1AX describes Link Aggregation Groups (LAGs) that present compatible
parallel full-duplex links as a logical link. LACP coordinates compatible
aggregation participants. “EtherChannel” is Cisco's product terminology;
PAgP is a separate Cisco-proprietary negotiation protocol. Do not assume that
different vendors' modes, defaults or commands are interchangeable.

Aggregation can provide more aggregate capacity across traffic flows and keep
the logical link available when a member fails, subject to configuration and
the failure being limited to a member link. Load distribution is commonly
hashed; one flow need not receive the sum of all member rates. Parallel cables
that share the same conduit, switch, power or upstream device do not protect
against failure of that shared dependency.

**Applied check:** compare the configured channel members, protocol/mode,
VLAN/trunk attributes, operational member state and counters at both ends.
Treat a port-channel showing “up” as one observation, not proof every intended
member is carrying traffic or that a full path is redundant.

## 5. Layer 3: routes and next hops

A router forwards IP packets between networks using its routing information
and policy. In a common host workflow:

1. The host compares the destination address with its own configured prefix.
2. If the destination is on-link, it resolves the link-layer address for that
   peer (ARP for IPv4; Neighbor Discovery for IPv6).
3. If the destination is remote, it sends the frame to its configured
   first-hop router.
4. The router selects a matching route and next hop, subject to routing and
   forwarding policy.

IPv4 router requirements describe choosing the most-specific matching network
prefix (longest-prefix match). A default route is a least-specific fallback,
not proof that every remote destination is reachable. The next hop and egress
link must also work.

| Route source | Study meaning |
|---|---|
| Connected | A network attached to an active local interface |
| Static | An administrator-configured destination and next-hop/path |
| Dynamic | A route learned/selected through a routing protocol |
| Default | A catch-all candidate used when no more-specific route matches |

Route-selection details such as preference between protocols and equal-cost
routes vary by implementation. “Lowest metric wins” is not a universal rule
across different protocols or vendors. First identify the matching prefix;
then inspect the platform's route-source preference and metric semantics.

### Link-state, distance-vector and inter-domain routing

- **OSPFv2:** an Interior Gateway Protocol using link-state information and a
  topology database to calculate paths within an autonomous system.
- **RIP v2:** an Interior Gateway Protocol using a distance-vector approach.
  RFC 2453 specifies a finite hop-count metric and a maximum usable path of
  15 hops; this is a protocol limit, not a general measure of path quality.
- **BGP-4:** exchanges reachability information between autonomous systems and
  supports policy-driven inter-domain routing. It is not simply “the Internet
  version of OSPF.”

Convergence means relevant routers have updated forwarding knowledge after a
change; it is not the same as application recovery or uninterrupted service.
Metrics, policy, protocol configuration, route filtering and topology all
matter. Compare the same destination and evidence snapshot when explaining why
one path was selected.

## 6. ACLs: permit/deny policy for traffic

An IP ACL is an ordered set of conditions applied at a particular device,
interface, direction and processing stage. A rule can distinguish source,
destination, protocol and sometimes ports or other fields. On Cisco IOS/XE
examples, evaluation is sequential and the first matching entry decides;
unmatched traffic is denied by an implicit final deny. Other products and ACL
types can differ, so use the documentation for the lab's platform.

Before interpreting an ACL, write down a flow tuple:

`source IP / destination IP / protocol / source port / destination port / interface / direction`

Then identify which applied list sees that packet, check rule order, and inspect
the first matching condition and counters. An ACL permits or blocks matching
traffic; it is not by itself traffic shaping, encryption, or user
authentication. A missing explicit “deny” line does not necessarily mean
“allow.”

## 7. Redundancy: links, routing and first-hop gateways

Keep the failure being addressed explicit:

| Mechanism | Failure it may help with | Important limit |
|---|---|---|
| STP/RSTP/MSTP | Redundant Layer 2 paths | Only the computed loop-free topology forwards normally |
| LAG/LACP | A member link fails | Does not automatically survive failure of shared endpoints or conduits |
| Dynamic routing | A routed path/topology changes | Requires consistent routing configuration and policy |
| First-hop redundancy (for example VRRP) | A default gateway/router fails | Peers, virtual addressing and host behavior must be configured correctly |
| Backup power / diverse physical paths | Specific power or path failures | A second component is not diverse if it shares the same failure cause |

RFC 9568 defines current VRRPv3 for IPv4 and IPv6 and obsoletes RFC 5798.
The lecture's machine transcript garbles protocol names around 32:17-32:35;
verify those names with the slide/audio before correcting the lecture notes.

## Decision trees for analysis

These are study aids for the supplied coursework, not commands or a substitute
for an assigned lab procedure.

### A. Does the destination use local Layer 2 or a router?

```text
Start with the source IP/prefix and intended destination IP
  ├─ Destination matches the source's configured on-link prefix?
  │    ├─ Yes → inspect link/VLAN, then ARP (IPv4) or Neighbor Discovery (IPv6)
  │    │         → inspect switch MAC learning/forwarding evidence
  │    └─ No  → inspect the host's default gateway and first-hop frame
  └─ At the router → find matching routes
       ├─ No route/default route → document where forwarding stops
       └─ Route found → choose most-specific prefix
            → verify next-hop resolution and egress
            → check applicable ACL/policy and counters
            → compare observed return path and application result
```

Do not infer a failed application solely from a failed ping: ICMP may be
filtered, and the application path/port can differ.

### B. What does a redundant Layer 2 link do?

```text
Are the parallel ports explicitly configured as one supported LAG?
  ├─ Yes → check both-end protocol/config compatibility and member states
  │         → compare traffic/counters; one flow may use one member
  └─ No  → inspect spanning-tree root, port roles and forwarding/blocking states
            → is the blocked path expected for loop prevention?
                 ├─ Yes → document the standby path; do not force it forwarding
                 └─ No  → preserve outputs and compare topology/config to the lab
```

If a lab-authorized member/path failure is performed, record the before/after
state and the exact recovery behavior. Do not inject a failure outside the
provided isolated exercise.

### C. Which route is selected?

```text
List routes that match the destination
  ├─ None → no matching route
  └─ One or more → select the most-specific matching prefix
       ├─ One candidate → inspect next hop and egress
       └─ Equal-prefix candidates → use the platform's source preference,
                                    metric and equal-cost rules
                                    → inspect selected next hop
```

Synthetic example: if a table contains `10.4.0.0/16`, `10.4.10.0/24`, and
`0.0.0.0/0`, destination `10.4.10.50` matches all three, but `/24` is the
most specific. Destination `10.4.30.5` matches `/16`; a destination outside
`10.4.0.0/16` may match the default. These are invented study addresses, not
lab values.

### D. How is an ACL decision explained?

```text
Identify the packet fields and ACL attachment/direction
  → evaluate entries in documented order
      ├─ First matching permit → ACL permits at this point; later policy may act
      ├─ First matching deny   → ACL blocks at this point
      └─ No explicit match     → check the platform's implicit/default action
  → inspect counters/logs and the next forwarding/policy stage
```

The final result can depend on other ACLs, firewall state, routing, and
application behavior; a single ACL result is not proof of end-to-end access.

## Future lab: capture-to-study workflow

The lab sheet, topology, device/software versions, task boundaries and required
commands are **NOT_SUPPLIED**. The steps below define how future evidence will
be organized, not what configuration the lab requires.

### Preserve evidence before explaining it

1. Save the supplied lab instructions and note the authorized isolated
   environment, starting state and objective.
2. Capture original screenshots, terminal output, video/audio and relevant
   exported configuration without editing them. Store each capture with its
   original filename, timestamp if available and SHA-256 digest.
3. Keep Whisper transcripts, OCR, parsed outputs, student observations and
   assistant explanations in separate files. Mark recognition uncertainties;
   never replace raw evidence with corrected text.
4. For each action, link the exact instruction, source file, screenshot/video
   timestamp, command/output or UI observation, and the decision that followed.
5. After the exercise, reconstruct both the chronological procedure and the
   decision branches from the captured evidence. Mark gaps as `NOT_SUPPLIED`,
   `NOT_OBSERVED` or `NOT_VERIFIED`, rather than filling them from a typical
   configuration.
6. Human-review each explanation against the exact lab source and preview.
   Record student corrections separately from the original capture and from
   generated interpretation.

### Reusable lab-step record

| Field | Record |
|---|---|
| Objective / task ID | `NOT_SUPPLIED` until the lab sheet is captured |
| Preconditions / topology | Actual devices, links, addressing and starting state |
| Source locator | Lab instruction page/step, capture path, media timestamp |
| Observed state | Exact output or visible state; distinguish observation from inference |
| Decision point | The question that selected the next branch |
| Action taken | Only the action shown in the authorized lab record |
| Expected / actual | Keep expected behavior separate from measured outcome |
| Explanation | Protocol/Layer concept and why this action matters |
| Application | Where the same reasoning is useful outside the lab |
| Failure branch / alternative | Other explanation considered and evidence needed |
| Review status | `PENDING`, `HUMAN_REVIEWED` or `UNVERIFIED`, with reviewer/date |

Each later lab can add its own procedure, decision tree and applied examples
without changing this lecture's raw evidence. The searchable course index
indexes assistant notes and supported timestamped captures; every result
retains a source path, locator, source type and file hash.

## Practice: explain, apply, verify

1. Explain why a VLAN trunk is different from an access port. Name two
   configuration facts you would verify at both ends.
2. A switch has two redundant paths. Explain what STP is expected to do and
   what evidence would show which path is forwarding.
3. Compare a static route, an OSPF-learned route and a default route. For one
   synthetic destination, show the matching prefixes and selected route.
4. Given an ordered ACL and a packet's five-tuple, identify the first match
   and explain what the result does and does not establish.
5. Explain why link aggregation may improve total throughput while one
   conversation still uses only one physical member.
6. Pick a failure—member link, switch, power feed or default gateway—and say
   which redundancy mechanism is relevant and what shared dependency could
   still defeat it.
7. Replay one future lab step from its capture: state the objective, evidence,
   decision, actual result and real-world application without inventing a
   missing command or outcome.

No instructor answer key was supplied. Check exact course terminology and
assessment expectations against the original lecture, licensed materials and
lab instructions.

## Primary references consulted

These sources support the bounded concepts cited above. Vendor examples are
platform-specific; the guide intentionally avoids giving configuration
commands for an unspecified lab device.

- IEEE 802.1Q public project page: [Bridges and Bridged Networks](https://1.ieee802.org/maintenance/802-1q-2022-rev/).
  Its project page describes bridges and VLANs; the displayed maintenance
  revision is a draft, not a final replacement standard.
- IEEE 802.1AX public project page: [Link Aggregation](https://1.ieee802.org/tsn/802-1ax-rev/).
- Cisco: [VLAN trunks, Catalyst 9300 IOS XE 17.17](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9300/software/release/17-17/configuration_guide/vlan/b_1717_vlan_9300_cg/configuring_vlan_trunks.html).
- Cisco: [Spanning Tree Protocol, IOS XE 17](https://www.cisco.com/c/en/us/td/docs/switches/lan/c9000/lyr2-fwd/stp/stp-configuration-guide/m-stp.html).
- Cisco: [EtherChannels and LACP, Catalyst 9300 IOS XE 17.17](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9300/software/release/17-17/configuration_guide/lyr2/b_1717_lyr2_9300_cg/configuring_etherchannels.html).
- Cisco: [Ethernet collision counters and half-duplex limits](https://www.cisco.com/c/en/us/support/docs/interfaces-modules/port-adapters/12768-eth-collisions.html).
- IETF RFC 1812: [IPv4 router requirements and forwarding](https://www.rfc-editor.org/rfc/rfc1812.html).
- IETF RFC 2328: [OSPF Version 2](https://www.rfc-editor.org/rfc/rfc2328.html).
- IETF RFC 2453: [RIP Version 2](https://www.rfc-editor.org/rfc/rfc2453.html).
- IETF RFC 4271: [BGP-4](https://www.rfc-editor.org/rfc/rfc4271.html).
- IETF RFC 9568: [VRRP Version 3 for IPv4 and IPv6](https://www.rfc-editor.org/rfc/rfc9568.html).
- Cisco: [ACL behavior, IOS XE 17](https://www.cisco.com/c/en/us/td/docs/switches/lan/c9000/security/acls/acls-configuration-guide/access-control-lists.html).
- Cisco: [IP access-list order and implicit deny](https://www.cisco.com/c/en/us/support/docs/security/ios-firewall/23602-confaccesslists.html).

Searches were targeted to these topics and opened the listed primary/vendor
pages. They were not an exhaustive standards review, proof of course alignment,
or verification of the lab environment; see the [source record](source-record.json).
