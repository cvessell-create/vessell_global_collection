# TCP versus UDP: comparison, specialties and cyberattacks

Assistant-authored coursework draft, October 28, 2026. `week-03` is a filing
label, not a verified instructor week number. The exact
[assignment response](response.md), [structured knowledge](knowledge.json) and
[source record](source-record.json) accompany these searchable notes.
This is original explanatory material, not a video transcript or instructor key.

## Assignment quick answers

**Compare and contrast TCP and UDP:** both are transport protocols over IP
using ports. TCP offers a connection-oriented reliable ordered byte stream;
UDP offers connectionless datagrams without built-in delivery/order guarantees.

**Do we still need both protocols?** Yes: complete ordered transfers and
independently handled, deadline-sensitive messages have different requirements.
Upper protocols such as QUIC can add reliability and security over UDP.

**TCP specialty:** a reliable ordered byte stream for applications that need
complete data, with connection failure handling still required.

**UDP specialty:** independent datagrams, no UDP handshake and application
control over recovery and timeliness; not a universal speed guarantee.

**Cyberattacks and mitigations:** TCP SYN floods target incomplete-connection
resources; SYN cookies/caches and service-specific filtering can help. UDP
reflection/amplification can exploit spoofed source addresses and suitable
responders; source validation, restricted recursive DNS and upstream mitigation
address different parts of that path. These attack explanations come from
RFC 4987 and RFC 5358, not the supplied video.

## Video access and user-supplied transcript

The supplied [YouTube video](https://www.youtube.com/watch?v=bDjP6bQLy3M)
is titled *tcp vs udp compared and explained in simple terms | CCNA 200-301*,
by NETWORKING WITH H. The page lists a duration of 6:38, an October 26, 2020
publication date and four chapter markers:

- [00:00: transport introduction](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=0s)
- [01:49: TCP functionality](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=109s)
- [04:20: UDP functionality](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=260s)
- [05:18: comparison](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=318s)

The legitimate Show transcript control opened an empty panel: zero transcript
segments were available during inspection. The player then displayed a playback
error and a captions-unavailable control. Its media element never loaded playable
data during the check. These observations do not establish that no captions
exist elsewhere or that the video is unavailable to the owner.

A targeted web search did not return a usable transcript. These initial failed
attempts are preserved in the source record. The owner subsequently pasted a
timestamped transcript into this conversation on October 28, 2026, spanning
00:00 through the final supplied cue at 06:28. This now supports transcript-based
study notes, but is not a browser caption export or an audio-verified transcript.
The last cue is ten seconds before the page's listed 06:38 duration; cue timing
alone does not establish missing speech or complete coverage.

No full audio/video or caption file was downloaded. Whisper was not run.
The following timestamped paraphrases distinguish the supplied transcript from
the standards-based qualifications. They do not reproduce the full transcript.
The transcript and watch page belong to the same video source lineage, not
independent corroboration.

## Timestamped video concepts and qualifications

**[00:00-00:52](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=0s): transport choice.**
Introduces TCP and UDP over IP, selected for application requirements.
Qualification: "iv protocol" appears to be a transcription error for IP.

**[00:56-02:31](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=56s): reliable transfers.**
Uses complete files and intact web content to motivate TCP reliability and
ordering. Qualification: TCP provides a reliable ordered byte stream, not an
unconditional promise that transfer always succeeds. Web content can also use
QUIC over UDP.

**[02:35-03:46](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=155s): connection setup.**
Describes sequence/acknowledgment state, a three-step handshake and FIN closure.
Qualification: read "sync" as the apparent SYN transcription. The conventional
sequence is SYN, SYN-ACK, ACK. Establishment does not authenticate a user or
negotiate a service's listening port.

**[03:51-04:14](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=231s): TCP examples.**
Describes retransmission and names FTP, SSH, Telnet, SMTP and HTTPS.
Qualification: these are presenter examples, not transport exclusivity or
security endorsements. HTTPS can also use QUIC; reliable delivery alone does
not provide encryption.

**[04:20-05:14](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=260s): UDP service.**
Describes connectionless delivery without built-in guarantees and names TFTP
and NTP. Qualification: "send and forget" does not forbid application feedback.
"syslock" and "rgsb" are unresolved transcript terms; do not silently convert
them to protocol names.

**[05:18-06:17](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=318s): comparison.**
Contrasts setup, loss/order handling and reliability-versus-timeliness needs;
gives gaming as a UDP use case. Qualification: TCP reorders bytes for delivery
even if network segments arrive out of order. Neither a universal UDP speed
advantage nor a fixed TCP resource penalty follows without measurements.

**[06:17-06:28](https://www.youtube.com/watch?v=bDjP6bQLy3M&t=377s): use cases and closing.**
Lists VoIP, video streaming, games and live broadcasts as UDP uses.
Qualification: applications may use different transports. The presenter's TCP
prevalence statement is not verified by traffic measurements here.

The supplied transcript does not discuss cyberattacks or mitigations. The
SYN-flood, reflection/amplification and defense material below comes from the
separately cited RFCs, not from this video.

## TCP reliable stream

TCP is connection-oriented and provides an ordered, reliable byte stream
between applications. Sequence numbers, acknowledgments and retransmission
support loss recovery. TCP also manages receiver flow and network congestion.
Reliability does not mean delivery can never fail: connections can time out,
reset or become unusable. Applications must still detect errors.
See [RFC 9293, section 2.2](https://www.rfc-editor.org/rfc/rfc9293.html#section-2.2).

A byte stream does not preserve the application's original write boundaries.
A receiver may need length prefixes, delimiters or another application framing
scheme. The conventional three-way handshake establishes transport state, not
the identity of a user, encryption or application authorization.

## UDP datagrams

UDP sends individually framed datagrams without TCP's connection-establishment
procedure. It preserves datagram boundaries but does not itself guarantee
delivery, ordering or duplicate suppression. Its fixed header is eight bytes.
An application that needs acknowledgments, retransmission, flow management,
congestion management or peer authentication must obtain those functions through
its own design or a protocol layered above UDP.
See [RFC 768](https://www.rfc-editor.org/rfc/rfc768.html) and
[RFC 8085](https://www.rfc-editor.org/rfc/rfc8085.html).

Connectionless does not mean a program cannot maintain sessions or keep state
while using UDP. It describes the transport service. UDP applications must not
ignore congestion simply because UDP itself has no inherent congestion control.

## TCP UDP comparison

| Property | TCP | UDP |
| --- | --- | --- |
| Application service | Ordered byte stream | Individual datagrams |
| Connection setup | Establishes transport state | No UDP handshake |
| Loss recovery/order | Provided by TCP while the connection operates | Not provided by UDP itself |
| Message boundaries | Application must frame messages | Datagram boundaries preserved |
| Congestion/flow control | TCP mechanisms | Must be addressed by the application or upper protocol |
| Header | At least 20 bytes, options can increase it | 8 bytes |
| Security | No built-in application encryption/authentication | No built-in application encryption/authentication |
| Special strength | Reliable ordered stream abstraction | Minimal datagram service and application control |

Both use ports to demultiplex applications and are carried over IP. Port numbers
do not prove which protocol is actually running or whether an operation is
authorized. Neither transport should be equated with end-to-end security.
Checksums detect certain errors; they are not cryptographic sender authentication.

## Do we still need both protocols?

Yes. The requirement for an ordered reliable stream is different from the
requirement for independently handled datagrams. Replacing UDP everywhere with
TCP would impose stream ordering, transport state and recovery behavior on
applications that may need different loss/deadline policies. Replacing TCP
everywhere with bare UDP would force many applications to rebuild stream
delivery, congestion handling and failure behavior.

Higher-level designs can combine strengths. QUIC is a UDP-based secure transport
that adds streams, loss recovery and other mechanisms above UDP. It is an
important counterexample to the claim that all UDP-based applications must be
unreliable or insecure. QUIC's capabilities come from QUIC and its associated
protocols, not bare UDP.
See [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html).

## UDP specialties and appropriate uses

UDP is useful when independent messages, low setup overhead, application-defined
recovery or delivery to multiple receivers fit the task. Real-time media and
interactive updates can value a fresh update over a late retransmission.
Small query/response exchanges are another fit. The classic UDP specification
identifies name service as an application; this does not mean every DNS
transaction must use UDP or that every query fits in one datagram.

UDP is not always faster. Actual latency and throughput depend on payload,
network loss, congestion, implementation and any added upper-layer mechanisms.
The best choice follows measured application requirements, not a universal
speed ranking. Some real-time applications use reliability selectively.

## TCP specialties and appropriate uses

TCP is useful when missing or reordered bytes cannot simply be skipped and
the application wants an established reliable stream: for example, file transfer,
remote administration and many transactional exchanges. These are engineering
examples, not a rule that a named application can use only one transport.
An application still needs message framing, validation, authentication and
appropriate cryptographic protection.

TCP's ordered delivery can delay later bytes behind a missing earlier segment
in the same stream. That tradeoff may be desirable for complete data transfer
and undesirable for deadline-sensitive independent updates. It is not proof
that TCP performs poorly in every real-time situation.

## UDP cyberattacks: reflection and amplification

UDP reflection attacks can involve requests with a spoofed victim source
address sent to a service that replies to that address. If replies are larger
than requests, amplification adds volume. A usable reflector, permitted source
spoofing and a suitable response behavior are prerequisites; UDP alone does not
guarantee amplification. An open recursive DNS resolver is a documented example.
See [RFC 5358, sections 1-4](https://www.rfc-editor.org/rfc/rfc5358.html#section-1).

Defensive priorities include network source-address validation, limiting
recursive DNS to intended clients, reducing unnecessary service exposure and
coordinating volumetric protection upstream. Restricting recursion is not the
same as blocking all public authoritative DNS service. Mitigation must match
the service's actual role. No attack requests were generated for this coursework.

## TCP cyberattacks: SYN state exhaustion

A TCP SYN flood targets resources associated with incomplete connection
establishment. Depending on the implementation, many unfinished handshakes
can consume state and deny legitimate connections. This is different from
exhausting raw network capacity; a volumetric flood can also use TCP packets.
See [RFC 4987, introduction](https://www.rfc-editor.org/rfc/rfc4987.html#section-1).

Defenses can include SYN cookies/caches, carefully designed filtering or proxies
and capacity-aware monitoring. RFC 4987 discusses their tradeoffs rather than
promising one universal fix. Completed TCP connections can also carry malicious
application requests; transport reliability does not validate their content.
Patch management, application validation and authorization remain separate.

## Neither protocol automatically makes a service safe

A UDP datagram is not proof of malicious activity, and a successful TCP handshake
is not proof of a trustworthy peer. For either transport, examine actual
service exposure, actor capabilities, access controls, cryptographic protection,
rate/capacity limits, application parsing and monitoring.
Protocol choice should be based on workload and deployment evidence; a blanket
ban on one transport can break legitimate services without fixing their design.

## Original conceptual diagram

```mermaid
flowchart TD
  A[Application requirement] --> B{Ordered reliable byte stream needed?}
  B -->|Yes| C[Consider TCP plus application security and framing]
  B -->|Independent messages or custom transport behavior| D[Consider UDP plus required upper-layer mechanisms]
  C --> E[Verify authentication, resource budgets and exposed services]
  D --> E
  E --> F[Measure behavior under declared loss, load and failure conditions]
```

This is an explanatory decision aid, not a universal protocol selector or a
measured network design. QUIC demonstrates why the application-facing service
must be considered separately from its underlying UDP carrier.

## Knowledge-base retrieval

The existing coursework index automatically reads this folder's `notes.md`
as `assistant-notes`. It does not interpret `knowledge.json` as a trained model.
The structured file provides reusable claims, source IDs, qualifications and
the original assignment prompt for another explicitly chosen consumer.

Example queries after building a fresh index:

- `TCP UDP comparison`
- `UDP reflection amplification`
- `TCP SYN flood`
- `UDP QUIC reliability`
- `Do we still need both protocols`

Retrieved passages retain derivative status and source headings. A lexical
match is not an independently verified answer. Use the linked RFCs to check
the technical claims and the video links to revisit the original presentation.
