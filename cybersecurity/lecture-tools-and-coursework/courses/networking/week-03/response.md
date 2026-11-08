# Discussion response draft: TCP and UDP

**Prompt:** Compare and contrast TCP and UDP. Do we still need both protocols?
Why or why not? How are these protocols used in cyber attacks? Does UDP have
a specialty? How about TCP?

**Source boundary:** This is an original, source-attributed answer for student
review. Initial browser playback/transcript attempts failed; the owner then
supplied a timestamped transcript covering cues from 00:00 to 06:28. Its
reliability/ordering discussion (01:43-04:14) and UDP/comparison discussion
(04:20-06:23) inform this answer, with technical qualifications from the primary
references below. No audio verification or complete-caption-export claim is
made. Attack and mitigation material comes from RFCs, not the video.

TCP and UDP are transport-layer protocols that use ports to deliver data to
applications, but they offer different services. **TCP is connection-oriented
and provides a reliable, ordered byte stream.** It uses mechanisms such as
sequence numbers, acknowledgments and retransmission to handle loss.
**UDP is connectionless and sends individual datagrams**, without built-in
guarantees of delivery, ordering or duplicate protection. TCP gives applications
more transport services; UDP gives them a smaller mechanism on which to build
the behavior they need. Neither protocol alone encrypts traffic or authenticates
an application user. [1][2]

**We still need both because applications have different requirements.**
TCP's specialty is transferring complete, ordered data without requiring each
application to implement a reliable stream. File transfers, remote administration
and many transactional services benefit from that abstraction. UDP's specialty
is independent messages, low connection-setup overhead and application control
over deadlines and recovery. Live media or interactive updates may prefer a
fresh message to a retransmitted message that arrives too late. That does not
mean UDP is always faster or that a UDP-based application cannot be reliable.
For example, QUIC runs over UDP and adds secure, stream-based transport behavior.
UDP applications also need appropriate congestion controls. [1][2][3][4]

Both protocols can be abused in cyberattacks. **TCP SYN floods** can consume
server resources associated with incomplete handshakes and prevent legitimate
connections. SYN cookies/caches and carefully designed filtering or proxies
are possible defenses, with implementation-specific tradeoffs. TCP can also
carry malicious application traffic: reliable delivery is not content validation.
**UDP reflection/amplification attacks** can exploit source-address spoofing and
services that send replies to a victim, sometimes much larger than the original
requests. Open recursive DNS resolvers are a documented example. Defenses include
source-address validation and restricting recursive service to intended clients.
Volumetric attacks may also require upstream mitigation. [5][6]

In short, TCP specializes in a reliable ordered stream, while UDP specializes
in a minimal datagram service with flexibility above it. The right choice
depends on the application. Security depends on service configuration,
authentication, resource controls and application behavior—not simply on
choosing TCP instead of UDP.

## References

1. Eddy, W. (Ed.). (2022). *Transmission Control Protocol (TCP)*.
   RFC 9293, section 2.2. https://www.rfc-editor.org/rfc/rfc9293.html#section-2.2
2. Postel, J. (1980). *User Datagram Protocol*. RFC 768.
   https://www.rfc-editor.org/rfc/rfc768.html
3. Eggert, L., Fairhurst, G., & Shepherd, G. (2017). *UDP Usage Guidelines*.
   RFC 8085. https://www.rfc-editor.org/rfc/rfc8085.html
4. Iyengar, J., & Thomson, M. (Eds.). (2021). *QUIC: A UDP-Based Multiplexed
   and Secure Transport*. RFC 9000. https://www.rfc-editor.org/rfc/rfc9000.html
5. Eddy, W. (2007). *TCP SYN Flooding Attacks and Common Mitigations*.
   RFC 4987. https://www.rfc-editor.org/rfc/rfc4987.html
6. Damas, J., & Neves, F. (2008). *Preventing Use of Recursive Nameservers
   in Reflector Attacks*. RFC 5358. https://www.rfc-editor.org/rfc/rfc5358.html

Supplemental viewing: NETWORKING WITH H. (2020, October 26).
*tcp vs udp compared and explained in simple terms | CCNA 200-301* [Video].
YouTube. https://www.youtube.com/watch?v=bDjP6bQLy3M
Page metadata/navigation was inspected directly; the transcript was supplied
by the owner in chat. The transcript's absolute delivery/speed claims are
qualified above rather than adopted as universal guarantees.
