# Networking study unit: Chapters 4 and 5

Assistant-authored study draft, October 28, 2026. `week-02` is an organizational
folder, not a verified instructor week number. Textbook: *Fundamentals of
Communications and Networking*, Third Edition, Jones & Bartlett Learning.
See [source access and limits](source-record.json), the
[machine-readable concept set](concepts.json) and [original diagrams](diagrams.md).
These explanations and diagrams are new teaching material, not copied book
pages, figures, assessment questions or an instructor answer key.

## Quick chapter summaries

### Chapter 4: The Physical and Data Link Layers

Layer 1 carries signals through a medium; Layer 2 organizes link-local delivery
into frames. Ethernet connects those jobs through interface, media and framing
standards. Cabling, transceivers, duplex, switching, distance and topology must
be compatible. Faster interfaces do not automatically remove bottlenecks
elsewhere in a path. Physical access, VLAN membership and switch configuration
matter to security, but none proves that an endpoint is trustworthy.

### Chapter 5: The Network and Transport Layers

IP addresses and routes packets across networks. Prefixes determine address
groupings; actual forwarding still depends on routes and policy. IPv4 and IPv6
have different addressing and neighbor-discovery details. Transport protocols
serve applications: TCP supplies a reliable ordered byte stream, while UDP
preserves datagram boundaries without providing a reliable stream. Reliability,
reachability, encryption, peer authentication and authorization are different
properties. They must be assessed separately.

## Study method and coverage

The shared reader exposed chapter titles, topic lists, selected sections,
summaries and page labels. This is not a page-by-page extraction of positions
106-168 or a complete replacement for either chapter. The reader's jump field,
slider and embedded printed-page labels did not consistently agree: a jump
request for 106 initially selected the Chapter 3 summary, while opening Chapter
4 showed embedded labels 107-108. Use chapter/section locators, not an assumed
numeric conversion. Reopen the licensed reader for the original figures,
specification tables, exercises and wording.

Supplemental explanations below connect foundational concepts to defensive
analysis. They are not claims that the textbook teaches a particular hardening
control. Mathematical examples use synthetic addresses; no network was probed.

## Chapter 4 detailed notes

### Physical signals and transmission media

Copper carries electrical signals, fiber carries optical signals, and wireless
uses radio propagation. Media decisions depend on interference, distance,
installation environment, cost, physical security and supported interfaces.
A working connector does not prove a cable or optic supports the required rate.
For fiber, check the transceiver, fiber type, wavelength, reach and connector
together rather than treating every optical link as interchangeable.

Structured cabling separates endpoint runs, patching and building/backbone
distribution. Labeling, consistent termination and measured installation tests
make faults easier to isolate. A wiring convention is not an encryption or
access-control mechanism. Consult the specific standard and device datasheet
before assigning a speed/distance guarantee; this draft does not reproduce
the book's cable and Ethernet specification tables.

### Bits, frames, packets and segments

A useful layered trace starts with application content, then transport data,
an IP packet and an Ethernet frame, finally signals. Encapsulation adds the
information needed at each boundary. An Ethernet frame is not an IP packet:
local link delivery and routed delivery use different addressing contexts.
At a routed hop, a packet normally travels inside a new outgoing link frame.
Routers also update appropriate hop/header fields; the packet is not necessarily
byte-for-byte unchanged.

### Ethernet addressing and frame fields

Ethernet commonly uses 48-bit MAC addresses. Source and destination MAC fields
identify link-layer participants for forwarding, not verified people or
applications. Addresses can be configured or spoofed, so a MAC address is not
a cryptographic identity.

At a high level, an Ethernet frame contains link addresses, a type/length
interpretation, payload and an error-detection field. Ethernet II commonly uses
an EtherType to identify the encapsulated protocol. Length-based IEEE 802.3
framing uses LLC-related interpretation. This is a conceptual comparison, not
a complete binary layout or substitute for the applicable standard.
Frame checks detect transmission errors; they do not authenticate the sender
against an adversary who can construct a new valid frame.

### Shared media, collisions and duplex

Historical shared half-duplex Ethernet needed a contention mechanism such as
CSMA/CD. A collision concerns simultaneous transmissions in that shared medium.
Do not equate it with every duplicate-address or forwarding problem. Modern
switched full-duplex links do not use collision detection to arbitrate a shared
half-duplex channel. Troubleshooting should inspect duplex and counters before
applying a legacy collision model to current equipment.

### Bridges, switches, routers and VLANs

A bridge or Layer 2 switch forwards frames within a link-layer domain using
learned forwarding information. A router forwards between IP networks using
routes and policy. A Layer 3 switch can perform routing too; the device's label
alone does not determine the function of a particular interface.

A VLAN logically separates a Layer 2 domain. Inter-VLAN communication needs a
configured forwarding path and policy. A VLAN is not encryption, and VLAN
membership does not authenticate an application. For an on-link interception
hypothesis, collect the actual port/VLAN, neighbor and switch evidence rather
than assuming that two private addresses share a LAN.

### Ethernet evolution and design

Ethernet has evolved across many link rates and media options. Workgroup,
building, campus and server-farm designs need different uplink capacity,
redundancy and failure-domain choices. The book's table of contents includes
Gigabit/10-Gigabit Ethernet and 25/40/100-Gigabit server/backbone topics; those
tables were not exhaustively reviewed in this study pass.

Design from workloads: number of endpoints, concurrency, traffic direction,
bursting and acceptable failure behavior. A fast server interface can still
feed a slower shared uplink. Redundant links require loop prevention or a
supported aggregation/routing design; adding a cable is not automatically
resiliency. Availability measurements must state load and failure conditions.

### Worked capacity example

Suppose eight synthetic clients each request 200 Mb/s through one 1 Gb/s uplink.
The offered aggregate is 8 x 200 = 1,600 Mb/s, exceeding the nominal 1,000 Mb/s
uplink. Even before overhead, sustained simultaneous demand cannot all pass at
the requested rate. This arithmetic identifies a potential capacity bottleneck,
not measured throughput or a security exploit.

## Chapter 5 detailed notes

### IP and best-effort routing

IP delivers addressed datagrams across links using forwarding decisions at
routers. Delivery, ordering and application success are not promised by IP.
IPv4 TTL and IPv6 Hop Limit bound forwarding lifetime; neither is an application
timeout or proof of a geographical distance.

The selected textbook IP section discusses packet sequencing broadly.
Technical precision: do not infer that IP provides TCP's ordered application
stream. RFC 9293 explicitly assigns reliable, in-order byte-stream service to
TCP. Fragment-related IP fields and TCP sequence numbers serve different jobs.
This is a technical qualification, not an instructor answer-key correction.

### IPv4 prefixes and subnet masks

IPv4 addresses are 32 bits. A prefix length states how many leading bits define
the network grouping. Historical classful labels are useful history, but
modern subnet calculations should use the actual CIDR prefix.

Synthetic example: `192.168.10.34/27` has network `192.168.10.32/27`.
The block spans `.32` through `.63`; conventional host addressing in that
subnet uses `.33` through `.62`. Address `.50` is inside that prefix; `.70`
is outside. The mask is `255.255.255.224`. Do not generalize the
network/broadcast-host subtraction rule to `/31`, `/32` or IPv6.

Being in a source prefix is an address calculation, not proof of actual
same-link access. VLANs, host routes, overlays, policy routing, firewalls and
misconfiguration can change the delivery path.

### Private, special and globally reachable addresses

RFC 1918 reserves `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`
for private IPv4 networks. Loopback and link-local addresses are different
special scopes. A language library's `is_private` property may include more
non-global ranges than RFC 1918 alone; read its actual version behavior.

A public address does not prove an authorized destination, and a private
address does not prove a malicious one. For SSRF analysis, the relevant issue
is whether an untrusted request can cross the server's allowed destination
boundary. Local-model exceptions must be explicit, not generalized to all
private networks.

### IPv6 and literal addresses

IPv6 addresses are 128 bits, normally written in hexadecimal groups. Leading
zeros can be suppressed and one consecutive zero sequence can be compressed.
URL syntax brackets an IPv6 literal so its colons are not confused with a port.
IPv6 is not automatically encrypted or trustworthy.

Synthetic example: `2001:db8:20::8/64` and `2001:db8:20::99` share a prefix,
while `2001:db8:21::1` does not. These are documentation addresses, not public
targets. IPv4/IPv6 family changes require a declared translation/dual-stack
model; a simple prefix calculator should not silently invent one.

### Next-hop delivery: ARP and NDP

For IPv4 over an Ethernet LAN, ARP associates an on-link IPv4 next hop with a
MAC address. For a routed destination, that next hop is typically a router,
not the remote server's MAC. IPv6 uses Neighbor Discovery for neighbor-related
functions, rather than IPv4 ARP. NDP is broader than a literal ARP replacement.

An ARP/NDP table is not the same as a switch MAC forwarding table or an IP
routing table. In a MITM hypothesis, an unexpected neighbor mapping is an
observation to investigate. It is not by itself proof of who changed it,
whether the actor can read TLS content, or whether the traffic reached them.

### TCP, UDP, reliability and security

TCP connection establishment normally uses SYN, SYN-ACK and ACK. Sequence
numbers, acknowledgments and retransmission support ordered byte-stream
delivery. Applications still need timeouts and message framing. A successful
TCP connection does not authenticate a peer or guarantee a successful service.

UDP sends datagrams without TCP's connection and reliable-stream machinery.
Applications can add their own reliability, congestion and security mechanisms.
UDP does not mean every application using it is insecure or incapable of
reliable behavior; TCP does not mean encrypted. Port numbers are conventions
and configuration, not proof of a running protocol.

### UC and differing workload requirements

IP can carry voice, video, messaging and bulk data, but they stress the network
differently. Real-time traffic is sensitive to delay, variation and loss; bulk
transfer emphasizes useful throughput. QoS allocates treatment under a stated
policy; it cannot manufacture capacity or prove confidentiality.

### Worked serialization example

Ignoring framing/other overhead and propagation, sending 1,500 bytes over a
100 Mb/s link takes `1500 x 8 / 100000000 = 0.00012 s`, or 120 microseconds.
At 1 Gb/s it is 12 microseconds. End-to-end delay also includes queueing,
propagation, processing and application work. These are arithmetic examples,
not measurements of the owner's network.

## Defensive application to auto-triage

The engine now accepts optional evidence-linked network context and computes
IP family, source network and destination-prefix membership without a probe.
It preserves declared media, transport, destination port and TLS claim.
It produces Layer 1-4 review questions and explicitly withholds reachability,
gateway discovery, exploit verification and authorization.

SSRF: ask which process initiates the connection, where the destination points
after DNS/redirects, and which route/egress policy is actually available.
MITM: distinguish on-link opportunities, routed path influence, transport
reliability and cryptographic peer authentication. Supply chain: a sound network
path does not authenticate a dependency publisher or make a downloaded patch
safe; preserve lock integrity, source identity and independent provenance checks.

## Recall and application questions

1. What changes between signals, an Ethernet frame, an IP packet and TCP data?
2. Which address does a switch use, and which information does a router use?
3. Why is the remote server's MAC not normally in a routed client's ARP table?
4. Why does a VLAN not replace TLS?
5. Why does TCP's handshake not prove server identity?
6. Are `.50` and `.70` inside `192.168.10.32/27`? Explain with the block boundary.
7. Why is a link-local metadata destination different from an ordinary public feed?
8. What evidence would distinguish a bad cable from an application authorization failure?
9. Why does a frozen dependency lock not establish that its contents are benign?
10. Which claims require a real measurement rather than an address calculation?

### Self-check explanations

The layers add different delivery contexts; switching and routing operate at
different boundaries. A routed Ethernet frame normally targets the local
router's MAC, while the IP packet targets the remote destination. VLANs separate
domains but do not encrypt content. TCP supplies reliable transport rather
than authenticated identity. In the example subnet, `.50` is inside and `.70`
is outside. Sensitive link-local services may be reachable from the server
even when the caller cannot reach them directly. Physical counters and link
tests differ from application identity/policy evidence. A lock establishes
selected bytes/versions, not benign authorship. Capacity, reachability,
on-path access and control effectiveness need appropriately scoped observation.

## Access and retrieval

The concept JSON contains original explanations, relationships, review prompts
and source IDs. The existing local BM25 coursework index reads this `notes.md`
as `assistant-notes`, not primary textbook text. Neither dataset creation nor
search trains a model. Review the exact notes before instructor submission.
No full ebook, publisher figures, private session URLs or ebook audio is included.
