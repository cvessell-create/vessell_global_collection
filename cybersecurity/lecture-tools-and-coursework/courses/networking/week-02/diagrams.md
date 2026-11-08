# Original networking teaching diagrams

Assistant-authored schematic diagrams for the Chapter 4-5 study unit.
These are not textbook reproductions, wiring instructions or measured topology.
Arrows show conceptual flow, not authorization or proven reachability.
The companion [notes](notes.md) explain assumptions and limitations.

## Encapsulation and physical transmission

```mermaid
flowchart TD
  A[Application message] --> B[Transport: TCP stream segments or UDP datagrams]
  B --> C[Network: IPv4 or IPv6 packet]
  C --> D[Data link: Ethernet frame on this link]
  D --> E[Physical: electrical / optical / radio signals]
```

Encapsulation is nested delivery context. Not every application uses Ethernet,
TCP or TLS; this diagram depicts alternatives rather than one mandatory stack.

## A routed path: local MAC addresses versus remote IP

```mermaid
flowchart LR
  A[Host A: source IP] -->|Frame to local router MAC| S[Access switch]
  S --> R[Router: inspect route and policy]
  R -->|New frame for outgoing next hop| T[Next link]
  T --> B[Host B: destination IP]
```

The remote destination IP need not change simply because the local frame does.
NAT and tunnels add separate transformations requiring explicit modeling.

## Physical design and an uplink bottleneck

```mermaid
flowchart LR
  A[Client group A] --> S[Access switch]
  B[Client group B] --> S
  C[Client group C] --> S
  S -->|Shared uplink capacity| R[Distribution / server network]
```

Aggregate offered load can exceed shared uplink capacity even with fast client
ports. No actual utilization or failure rate is implied by the diagram.

## Prefix arithmetic is only the first question

```mermaid
flowchart TD
  A[Source IP/prefix and destination IP] --> B{Same IP family?}
  B -->|No| C[Require explicit translation/dual-stack model]
  B -->|Yes| D{Destination within source prefix?}
  D -->|Yes| E[Check actual VLAN/link and neighbor resolution]
  D -->|No| F[Check route and configured next hop]
  E --> G[Verify policy, service and peer identity separately]
  F --> G
```

Neither branch proves a successful connection. The auto-triage calculator
performs the address arithmetic and asks for the missing deployment evidence.

## TCP handshake versus peer authentication

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: SYN
  S->>C: SYN + ACK
  C->>S: ACK
  Note over C,S: TCP established; encryption and identity not established by this alone
  C->>S: Separate application security negotiation when configured
  Note over C,S: Verify certificate/hostname or other actual peer-authentication mechanism
```

This is a conventional TCP teaching exchange, not a full state machine.
UDP applications may use different security mechanisms.

## Data delivery and software supply-chain trust

```mermaid
flowchart TD
  A[Declared download destination] --> B[Verify network policy and TLS identity]
  B --> C[Downloaded artifact bytes]
  C --> D[Check reviewed lock / digest binding]
  D --> E[Check publisher identity and independent release provenance]
  E --> F[Isolated build and regression evidence]
  F --> G[Human review and separate promotion decision]
```

Each check answers a different question. A digest supplied by a compromised
publisher cannot independently authenticate that same publisher.
