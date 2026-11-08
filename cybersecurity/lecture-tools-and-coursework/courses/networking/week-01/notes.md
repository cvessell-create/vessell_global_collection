# Networking - Week 1

Assistant-generated study notes based on the preserved machine transcript and
slide OCR. **Not an instructor answer key or human-verified transcription.**
Official course code, textbook edition and original slide deck: NOT_SUPPLIED.

## Source and access

- [Week 1 Lecture, Panopto](https://slu.hosted.panopto.com/Panopto/Pages/Viewer.aspx?id=dff6e47b-e241-43b7-856e-ae2101258817)
- [Timestamped indexed speech](./sources/search-transcript.txt)
- [Independent local recognition pass](./sources/local-whisper-transcript.txt)
- [Slide OCR and headings](./sources/search-slides.txt)
- [Source record and validation](./source-record.json)

"Independent" here means a separate recognition pass over the same lecture,
not independent factual corroboration. Original course material remains the
instructor/publisher's material; these are private derived study notes.
Publisher attribution visible in slide OCR: Jones & Bartlett Learning, LLC,
copyright 2022. This is source attribution, not a determination of reuse rights.

## Lecture map

| Time | Section | Study outcome |
|---|---|---|
| 00:00-00:44 | Week objectives | Connect business communication needs with network design |
| 00:45-05:56 | Chapter 1 | Communications evolution, UC, web/IoT/cloud |
| 05:57-10:42 | Chapter 2 | Translate business needs into technical requirements |
| 10:43-18:11 | Chapter 3 foundations | Models, protocols, switching, IP |
| 18:12-21:56 | Topology and architecture | Physical/logical layouts, client/server, intranet/extranet |
| 21:57-27:24 | Switching and routing | MAC tables, layer 2/3, VLANs, forwarding |
| 27:25-29:11 | Routing/resiliency and closing | Static/dynamic routes, virtualization; read chapters 1-3 |

Times are approximate navigation aids derived from source segments.

## 1. Communications evolution and business value

Source: speech 00:45-05:56; slide OCR 00:51, 02:12, 03:12, 05:12.

- The course moves from analog communication toward digital/IP-connected devices.
- Hyperconnectivity includes everyday devices, not only computers and phones.
  The lecturer uses a connected coffee maker as an illustration.
- Unified communications brings telephony, messaging, presence/availability,
  conferencing and collaboration into a coordinated environment.
- Compare store-and-forward communication (such as email) with real-time
  interaction; choose based on business needs, not a claim that one is always best.
- Benefits discussed include remote/mobile access, coordination, shorter
  project cycles and customer responsiveness.
- Cloud hosting, virtualization and dynamic provisioning alter how businesses
  obtain computing capacity. Do not conflate a cloud service with a single VM.

**Practice:** A team misses handoffs between email and chat. State the business
problem, propose a communications improvement, and identify how success could
be measured. Do not assume buying a tool alone solves the process problem.

## 2. Translate communication needs into network requirements

Source: speech 06:18-10:36, particularly 08:57-10:10.

Start with the problem and desired business outcome, then define technical
requirements. Avoid jumping directly to a product purchase.

| Requirement area | Questions to answer |
|---|---|
| Availability | What interruptions can the business tolerate? What redundancy is justified? |
| Performance | What bandwidth, latency, loss and application needs must be measured? |
| Physical infrastructure | What cabling, wireless coverage, power and equipment already exist? |
| Hosting | Which services are local/cloud, and what dependencies follow? |
| Endpoints | How many devices, what types, and what growth is expected? |
| Access/security | Who needs access? How will remote access and access controls work? |
| Traffic/service needs | Which applications carry voice/video/data? Is traffic prioritization needed? |
| Operations | How will monitoring, maintenance and centralized management work? |

The table is an assistant-organized study aid, not a quoted assignment rubric.
No numeric SLA or bandwidth requirement was supplied.

## 3. Models and protocols

Source: speech 11:05-16:02 and corresponding slide OCR.

The speech recognition is particularly garbled around 12:21-13:05. The following
is a **normalized study mapping**, not a verbatim transcription or verified
instructor answer key. Check the original slide/textbook for exact exam wording.

| OSI layer | Name | Four-layer TCP/IP grouping |
|---|---|---|
| 7 | Application | Application |
| 6 | Presentation | Application |
| 5 | Session | Application |
| 4 | Transport | Transport |
| 3 | Network | Internet |
| 2 | Data Link | Network access/link |
| 1 | Physical | Network access/link |

The course uses a four-layer TCP/IP presentation. Other teaching conventions
can split the link/physical functions; always identify the model being asked.

Examples in the lecture/slides: Ethernet/PPP for link access; IP/ICMP in the
internet/network discussion; TCP/UDP at transport; DNS, web, email and file
transfer protocols in application discussions. Some transcript acronyms are
corrupted. Do not memorize the corrupted spelling as a protocol.

**Caution:** "Routing makes sure packets get there" and "checksums guarantee
delivery" are oversimplifications. Keep routing, integrity checking,
retransmission/ordering and application behavior conceptually separate.
These are explanatory cautions, not a checked correction to an exam item.

## 4. Circuit switching, packet switching and IP

Source: speech 16:09-18:07.

- The lecture contrasts a dedicated circuit/path with breaking communication
  into packets that can traverse a packet network.
- Packet-switched does not mean every packet must follow a different path.
- TCP and IP perform different roles. The lecture associates TCP with
  reliable-stream service at OSI layer 4 and IP routing with layer 3.
- Avoid treating "reliable" as an unconditional guarantee that an application
  will complete despite arbitrary network failure.
- The lecturer mentions private addressing; do not infer that a private IP
  address alone is a security control.

**Practice:** Explain why choosing a path and retransmitting missing data are
different functions. State which model/layer vocabulary you are using.

## 5. Topology, architecture and trust boundaries

Source: speech 18:12-21:47; slide OCR 18:18-21:27.

- Physical topology describes actual devices/media; logical topology describes
  communication organization and traffic relationships.
- Compare star, mesh, partial mesh and hybrid arrangements in terms of cost,
  redundancy and failure modes rather than "best" without requirements.
- A DMZ is discussed as a separate placement for an internet-facing web server;
  placement alone does not establish correct firewall policy.
- Client/server and peer-to-peer describe different interaction patterns.
- The "internet/intranet/extranet" speech is garbled. Use the slide as context:
  an intranet is internal/private organizational access; an extranet extends
  access to selected outside participants. Verify exact wording for quizzes.

## 6. Switching and routing

Source: speech 21:57-27:30; OCR 21:54-27:39.

| Topic | Study distinction |
|---|---|
| Hub versus switch | Shared repeating behavior versus destination-aware frame forwarding; a switch does not eliminate all broadcasts |
| MAC table | Maps learned layer-2 addresses to forwarding ports, with relevant VLAN context |
| Router/routing table | Uses network-layer destination/prefix information for path/next-hop decisions |
| Layer-2 versus layer-3 switch | Layer-2 forwarding versus routing-capable operation; device capabilities/configuration matter |
| VLAN versus subnet | Logical layer-2 segmentation versus IP addressing/routing organization; related but not synonymous |
| Store-and-forward | Receive/examine a whole frame before forwarding |
| Cut-through | Start forwarding earlier; consider error-handling/latency tradeoffs |
| PoE | Deliver device power over supported Ethernet links |
| Static/dynamic routing | Administratively configured routes versus learned routes |
| Resiliency | Redundant links/paths need appropriate loop prevention and failover design |

These are normalized explanations, not quotations. A switch usually forwards
known unicast traffic to a selected port; broadcast/unknown/multicast behavior
needs context. The transcript phrase "individual broadcast" is not a reliable
definition of switching.

The lecture briefly mentions virtual network devices/containers and storage
concepts. STP/REP and HSRP appear in the slide OCR at 27:39; depth was limited.
Do not infer configuration competence from this overview.

## Retrieval practice

Generated prompts, not official homework or an answer key:

1. Map the seven OSI layers into the course's TCP/IP grouping.
2. Compare a MAC table with a routing table using one synthetic destination.
3. Explain physical versus logical topology using an office LAN.
4. Compare store-and-forward messaging with real-time communication.
5. Turn a remote team's communication problem into three measurable network requirements.
6. Explain why VLAN membership alone is not the same claim as permitted access.
7. Identify one cost and one resilience tradeoff in a mesh design.
8. Explain why a missing caption button did not mean this lecture had no searchable speech.

## Follow-up and future weeks

- Lecture closing (28:47): read chapters 1-3 and complete the assignments.
  Specific assignment prompts and due dates: NOT_SUPPLIED.
- The recording's Thursday office-hours suggestion is historical, not a current
  confirmed schedule. Check the actual class announcement.
- Add owner questions/corrections below with dates and exact supporting source.
  Do not replace preserved machine files.

### Owner review log

No owner corrections or human verification recorded yet.
