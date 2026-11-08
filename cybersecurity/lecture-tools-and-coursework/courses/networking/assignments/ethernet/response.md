# Ethernet Networks: Operation, Limitations, and Historical Success

<!-- Assistant-authored assignment draft, 2026-11-01. Review and personalize before submission. -->

## Media Access, Collision Domains, and Broadcast Domains

Ethernet is a family of wired networking technologies standardized through IEEE 802.3. Its success is not simply a story of increasing speed: Ethernet changed how devices share network capacity while retaining a recognizable link-layer architecture. Understanding it requires distinguishing historical shared Ethernet from modern switched Ethernet (IEEE Standards Association, 2023).

Traditional half-duplex Ethernet uses carrier sense multiple access with collision detection (CSMA/CD). A station listens before transmitting, but propagation delay means two stations can both detect an idle medium and transmit. If their transmissions collide, they stop and retry after randomized backoff intervals. Thus, contention can introduce variable delay. Modern switched, full-duplex Ethernet instead uses point-to-point links that support simultaneous transmission and reception. These links do not experience Ethernet collisions and do not use CSMA/CD (Cisco, n.d.-d).

A collision domain is the shared segment within which simultaneous transmissions can interfere. Coaxial buses and repeater hubs place attached stations in a shared collision domain; adding a hub does not isolate collisions. A switch separates the attached segments. Although introductory descriptions call each switch port a separate collision domain, a properly operating full-duplex link has no collisions to arbitrate. Switching therefore removes shared-media contention between those links, but congestion can still occur when several incoming flows compete for one outgoing port (Cisco, n.d.-d).

A broadcast domain is different: it is the Layer 2 scope over which broadcast frames are forwarded. Switching alone does not divide a single VLAN into separate broadcast domains. VLANs provide that logical separation, while communication between VLANs requires routing. Routers do not ordinarily forward the original Ethernet broadcast into another LAN (Cisco, n.d.-b).

The Wireshark lab illustrated these distinctions. A captured ARP request involving 172.30.0.254 and 172.30.0.2 carried VLAN ID 2. That observation connected an actual address-resolution exchange to VLAN membership; it did not measure collision behavior or physical cable performance. Separately, conflicting ARP mappings demonstrated why a MAC address is not proof of device authenticity. These are observations from the supplied virtual lab, not measurements of a production network (personal lab observations, November 1, 2026).

## Speed and Distance Limitations

Ethernet reach depends on the specific physical-layer standard and medium, not on the word "Ethernet" alone. Representative specifications include the following:

| Standard | Nominal rate | Medium and representative maximum reach |
|---|---|---|
| 10BASE5 | 10 Mb/s | Thick coaxial cable; 500 m per segment |
| 10BASE2 | 10 Mb/s | Thin coaxial cable; 185 m per segment |
| 10BASE-T | 10 Mb/s | Category 3 or better twisted pair; 100 m |
| 100BASE-TX | 100 Mb/s | Category 5 or better twisted pair; 100 m |
| 1000BASE-T | 1 Gb/s | Four-pair qualified copper cabling; 100 m |
| 10GBASE-T | 10 Gb/s | Qualified twisted-pair channel; up to 100 m |
| 10GBASE-SR | 10 Gb/s | Multimode fiber; 300 m on OM3 or 400 m on OM4 |
| 10GBASE-LR | 10 Gb/s | Single-mode fiber; 10 km |

Sources: Cisco (n.d.-a, n.d.-c, n.d.-d) and Ethernet Alliance (n.d.). These are link or segment reaches, not the maximum diameter of a routed network. Cabling quality, connectors, optics, and equipment qualifications matter. For example, not every copper transceiver implements the full reach of its associated standard. Advertised line rate also differs from application throughput because framing and higher-layer overhead consume capacity. Faster links do not automatically eliminate an oversubscribed uplink.

## Earlier Technologies and Ethernet's Competitors

"Before Ethernet" needs a chronological qualification. Early local connections evolved from links to terminals, printers, and other peripherals. ALOHAnet began operating in June 1971 and influenced Ethernet's shared-channel design, but it was an inter-island packet-radio system rather than an office wired LAN (University of Hawaiʻi at Mānoa, n.d.). Ethernet itself originated at Xerox PARC in 1973 (IEEE Standards Association, 2023).

Before Ethernet became dominant, competing LAN approaches included Cambridge Ring, Datapoint ARCNET, and IBM Token Ring. These used token-controlled access: possession of the token determined permission to transmit, rather than stations competing through Ethernet's contention mechanism (Computer History Museum, n.d.). They should be described as historical alternatives, not collectively as inventions predating Ethernet.

## Why Ethernet Became the De Facto Choice

Ethernet's dominance reflected a combination of standardization, practical migration, and improving economics. Digital Equipment Corporation, Intel, and Xerox backed a common Ethernet specification, supporting an industry ecosystem rather than a single-vendor installation model (Computer History Museum, n.d.). IEEE standardization provided a shared implementation framework (IEEE Standards Association, 2023).

Ethernet also evolved instead of remaining a shared coaxial bus. Switched full-duplex links removed its collision-related disadvantage, while copper and fiber options supported different distances and workloads. Successive speed increases let organizations retain familiar networking practices while upgrading capacity. The Ethernet Alliance identifies structured-cabling reuse, multivendor availability, migration flexibility, and cost efficiency as drivers of 10GBASE-T adoption (Ethernet Alliance, n.d.). These illustrate Ethernet's continuing economic appeal, not a measured explanation of every historical purchasing decision.

Ultimately, Ethernet won through an adaptable ecosystem, not universal technical superiority in every scenario. Token-based access offered a different approach to contention, but Ethernet combined broadly supported standards, usable infrastructure, and a continuing upgrade path. Its modern collision-free links and configurable broadcast boundaries explain both its everyday usefulness and the importance of careful network design.

## References

Cisco. (n.d.-a). *Cisco 10GBASE SFP+ modules data sheet*. https://www.cisco.com/c/en/us/products/collateral/interfaces-modules/transceiver-modules/data_sheet_c78-455693.html

Cisco. (n.d.-b). *Configure VLAN*. https://www.cisco.com/c/en/us/td/docs/switches/lan/c9000/lyr2-fwd/vlan/vlan-configuration-guide/configure-vlan.html

Cisco. (n.d.-c). *Connector and cable specifications*. https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst2960/hardware/installation/guide/2960_hg/higcable.html

Cisco. (n.d.-d). *Troubleshooting Ethernet*. https://www.cisco.com/en/US/docs/internetworking/troubleshooting/guide/tr1904.html

Computer History Museum. (n.d.). *Connections: Local networks*. https://www.computerhistory.org/revolution/networking/19/381

Ethernet Alliance. (n.d.). *10GBASE-T FAQs*. https://ethernetalliance.org/subcommittees/10gbase-t/faqs/

IEEE Standards Association. (2023, May 24). *Ethernet through the years: Celebrating the technology's 50th year of innovation*. https://standards.ieee.org/beyond-standards/ethernet-50th-anniversary/

University of Hawaiʻi at Mānoa. (n.d.). *AlohaNet*. https://manoa.hawaii.edu/engineering/about-us/history/alohanet.php
