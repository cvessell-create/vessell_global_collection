# Whole-book networking study guide

Original assistant-authored concept notes, October 28, 2026.
Book: *Fundamentals of Communications and Networking*, Third Edition,
Jones & Bartlett Learning. All 15 chapter titles were checked in the owner's
shared table of contents. This guide is **topic-based synthesis**, not an
extraction or a claim that every chapter was read.
Selected Chapter 4-5 sections have the more specific
[access record](../week-02/source-record.json) and
[detailed notes](../week-02/notes.md). Other chapter bodies were not reviewed
for this guide. Check the licensed book for exact scope, diagrams, tables,
terminology and exercises. No instructor answer key is supplied.

## 1. Evolution of Communication Technologies

Communications development can be understood as changes in representation,
switching, transmission and service integration. Analog/digital and
circuit/packet distinctions answer different questions; avoid treating them
as one single historical axis. Unified communications brings services together
but depends on identity, interoperability, reliable infrastructure and support.

Study task: compare a dedicated circuit, a packet-switched call and a messaging
service in terms of reserved resources, delay, failure behavior and operational
responsibility. Repository application: state which communication model an
attack-path assumption concerns rather than calling every network an Internet
connection. This paragraph is general teaching synthesis, not quoted history.

## 2. Solving Today's Business Communication Challenges

Start a network design with business requirements: who communicates, which
services are critical, how interruptions affect work, and what security,
privacy and budget constraints apply. A technical feature is useful only
relative to an identified requirement. Document availability targets and
tradeoffs rather than promising uninterrupted service.

Study task: translate a fictional help desk's voice, video and ticketing needs
into capacity, identity, recovery and support requirements. Repository application:
triage impact should name the affected function and missing deployment facts,
not assume maximum business harm from a scanner severity.

## 3. Circuit-Switched, Packet-Switched, and IP-Based Communications

Circuit switching reserves a communication path/resource model; packet switching
multiplexes independently forwarded units over shared resources. Sharing can
improve utilization but introduces queueing and variable delay. Layer models
help separate responsibilities; they are explanatory models, not proof that
every application maps perfectly into one implementation stack.

Study task: trace an application message through transport, IP, a local link
and signals. Repository application: separate reachability, service behavior
and application authorization. A failure at one layer does not establish a
failure or compromise at every other layer.

## 4. The Physical and Data Link Layers

Physical media carry signals; link protocols organize local delivery.
Ethernet framing, MAC addressing, switching, duplex and cabling compatibility
must be considered together. Link speed, usable throughput and reliability
are related but different measurements. Shared uplinks and failure domains
can dominate performance even when individual interfaces are fast.

Study task: explain why a VLAN is not encryption and why a frame checksum is
not adversarial sender authentication. Repository application: the offline
network review asks for media, link, VLAN and neighbor evidence without
claiming to discover a real topology. See the detailed Chapter 4 notes.

## 5. The Network and Transport Layers

IP addresses and routes datagrams. Prefixes group addresses, while routes,
neighbor resolution and policy determine actual delivery. TCP's ordered
byte-stream service and UDP's datagram service impose different application
responsibilities. Neither a transport handshake nor an IP address authenticates
a person or proves that a service request is authorized.

Study task: calculate a subnet boundary, identify the local next hop, and
separately identify the peer-authentication mechanism. Repository application:
network context computes prefix membership but leaves reachability,
gateway identity and exploitability unverified. See the detailed Chapter 5 notes.

## 6. The Session, Presentation, and Application Layers

Upper-layer reasoning concerns conversations, representation and application
services. Encoding makes data representable, compression changes size, and
encryption protects content under particular keys and protocols; these are
not interchangeable. Serialization formats introduce parser and validation
boundaries. Authentication and authorization remain distinct.

Architecture affects where processing and data reside, how components
communicate, and who operates them. Compare host-based, client-based,
client/server, multi-tier or cloud-hosted, and peer-to-peer designs against
workload, availability, data sensitivity, operating capacity, and recovery
needs. Centralization can simplify some management while concentrating
availability risks; distribution can aid scaling while adding coordination
and recovery complexity.

Ports identify transport endpoints used by services; they do not prove which
program is listening, who connected, or whether a request is authorized.
Separate the browser (application), HTTP (protocol), HTML (document format),
and URL (resource identifier) when tracing a Web request. The supplied slides
flag application threats and controls, but the reviewed text extraction
exposed only headings, so this guide does not infer a detailed slide threat
list.

Study task: trace a JSON request from a connection into parser validation,
identity checks and a permitted operation. Repository application: reject
unknown schema fields and ambiguous JSON, bound input sizes, preserve supplied
text as data rather than instructions, and keep draft generation separate
from release or execution.

The expanded [Chapter 6 study notes](chapter-06-notes.md) synthesize the
owner-supplied Week 3 slides. The ebook body was not accessed; see the
[source record](chapter-06-source-record.json) and editable
[OpenDocument version](chapter-06-notes.odt).

## 7. Layer 2 Networking

Local forwarding, learned MAC information, broadcast domains, VLANs and
redundancy shape which devices can exchange frames. The forwarding database,
ARP/neighbor cache and routing table answer different questions. A link-layer
observation should not be mistaken for an authenticated application identity.
Loops and topology changes are availability concerns as well as security context.

Study task: draw a switched VLAN with a router boundary and identify which
tables would explain a packet's local path. Repository application: retain
on-link interception as a conditional hypothesis requiring local access and
control evidence; do not infer it from address similarity alone.

## 8. Layer 3 Networking

Routing chooses a forwarding path according to installed routes and policy.
Longest-prefix reasoning concerns destination matching, but deployed selection
may also involve metrics, multiple tables or policy. Static and dynamic
approaches trade configuration control, scale and convergence behavior.
NAT changes address context; it is not peer authentication.

Study task: distinguish an address calculation from a route-table lookup and
from a successful authorized request. Repository application: reject implicit
mixed-family translation assumptions and request explicit routes, egress
controls, overlays and exceptions before assessing an internal attack path.

## 9. Network Infrastructure Implementations

Infrastructure design joins endpoint, access, distribution, core and service
needs into an operable system. Redundancy should target specific failures
and avoid common-mode dependencies. Naming, addressing, configuration
management, power and recovery plans all affect usable availability.
Capacity should be estimated from a stated workload and then measured.

Study task: describe one access-switch outage and one shared upstream failure;
show which redundancy would and would not help. Repository application:
record deployment assumptions and rollback boundaries before promoting a
patch; a locally passing fixture does not establish production resilience.

## 10. Wireless Networks

Wireless links add radio coverage, interference, shared airtime and mobility
to the networking model. Signal strength is not the same as capacity, and
network association is not the same as application trust. Authentication,
encryption and client isolation need explicit configuration and validation.
Roaming behavior depends on clients and infrastructure, not merely an SSID.

Study task: contrast weak coverage, congested airtime and failed authentication.
Repository application: preserve `wireless` as declared medium context and
ask for the actual on-path capability and peer checks. Do not equate physical
proximity or an observed network name with successful interception.

## 11. Wide Area Networks

WAN design considers distance, provider boundaries, latency, bandwidth,
resilience and operating cost. An overlay or tunnel adds a logical path over
an underlying network. A private service label or tunnel endpoint does not
alone establish encryption, trustworthy administration or application permission.
Provider diversity should be checked for shared physical dependencies.

Study task: distinguish a logical backup path from independently routed
physical redundancy. Repository application: include proxy, tunnel and egress
assumptions in a path assessment rather than assuming a source process uses
the owner's direct Internet connection.

## 12. Network Operations and Management

Operations needs a reliable inventory, configuration baselines, access
management, backups, change review, telemetry and recovery practice.
A dashboard presents observations; it does not authenticate every underlying
measurement. Good change records preserve what changed, who approved it,
what was tested and what rollback remains possible.

Study task: create a fictional change record with expected behavior,
negative tests and a rollback trigger. Repository application: preserve
evidence revisions and distinguish proposed patches, executed tests,
commits, deployment and human approval.

## 13. Network Auditing, Monitoring, and Incident Response

Auditing compares a declared system against requirements; monitoring observes
signals; incident response manages a suspected or confirmed adverse event.
An alert is not automatically a reproduced vulnerability, and an accessible
resource is not proof of exploitation. Preserve timestamps, acquisition scope,
source lineage, original evidence and contradictory observations.

Study task: separate an alert, a conditional attack hypothesis and a confirmed
test outcome in a synthetic incident. Repository application: normalize saved
scanner findings, retain unknowns, declare limits and avoid counting derivative
reports as independent corroboration. Do not automatically rotate credentials
or isolate systems merely because a report recommends it.

## 14. Network Security

Security combines identity, authorization, segmentation, secure transport,
software integrity, least privilege and detection/recovery. Confidentiality,
integrity and availability can fail through different paths. Defense in depth
means complementary boundaries, not repeating the same unverified assumption.
Threat modeling needs actual actor capabilities and prerequisites.

Study task: contrast an on-path actor, an SSRF-capable caller and a compromised
dependency publisher. Repository application: keep TLS identity, DNS pinning,
egress controls, lock integrity and artifact provenance separate; require
independently checked versions and regression evidence before claiming a
mitigation closes a finding.

## 15. Network Troubleshooting

Troubleshooting compares expected and observed behavior, narrows the failing
boundary, tests a specific hypothesis and preserves supported behavior.
Begin with non-invasive evidence and change one justified factor at a time.
A successful retry does not establish a root cause, and a passing test only
supports the behavior covered by its inputs.

Study task: distinguish DNS failure, route failure, refused transport,
certificate rejection and application authorization denial. Repository
application: use synthetic negative, positive and boundary tests, surface
errors explicitly, retain unresolved alerts, and document the next meaningful
evaluation rather than claiming universal safety.

## Cross-chapter learning workflow

Choose a concept, explain it without the book, draw an original example,
calculate or test the relevant behavior, then compare it against the licensed
chapter and correct the notes with attribution. Keep course answer wording
separate from broader technical qualifications. Store student corrections
as corrections rather than silently rewriting the source-access history.

The local coursework index can retrieve these assistant-authored explanations.
The [structured chapter map](chapter-map.json) records coverage and links.
No full-text replacement, publisher diagrams, model weights, training run,
network experiment or demonstrated course mastery is claimed.
