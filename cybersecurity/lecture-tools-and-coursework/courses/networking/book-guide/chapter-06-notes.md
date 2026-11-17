# Chapter 6: Session, Presentation, and Application Layers

Original assistant-authored study notes based on the owner-supplied *Network
Concepts Week 3* slide deck. The deck identifies this unit as Chapter 6 and
displays course code CYBR-5010. The licensed ebook chapter itself was not
accessed or copied. See the [source record](chapter-06-source-record.json) for
what was reviewed and its limits. These notes are a study aid, not a substitute
for the book, an instructor answer key, or a verified account of the full
lecture.

## The upper OSI layers

The OSI model gives a vocabulary for separating communication responsibilities;
it is a conceptual model, and real protocols do not always fit neatly into one
layer.

- **Session (Layer 5):** Use this layer to reason about organizing and managing
  an ongoing exchange between applications. Ask which side starts, maintains,
  resumes, or ends the interaction. Do not assume every system implements a
  distinct component called a session layer.
- **Presentation (Layer 6):** Focus on how data is represented between
  communicating systems. Encoding, serialization, compression, and
  cryptographic protection are different operations with different purposes.
  Their presence does not by itself establish that a message is valid or that
  a user is authorized.
- **Application (Layer 7):** Applications use network services and protocols
  to request or provide useful functions. A person typically interacts with
  an application, while that software handles the protocol details.

When analyzing a communication, describe what each operation does instead of
assigning every real-world feature to exactly one OSI layer.

## Application architecture and traffic

Architecture affects where processing and data reside, how components
communicate, and who operates them. Common patterns include host-based,
client-based, client/server, multi-tier or cloud-hosted, and peer-to-peer
designs. Centralized designs can simplify some management tasks while creating
concentration and availability concerns. Distributed designs can spread
processing or improve scaling, while adding coordination, administration, and
recovery complexity. Peer-to-peer designs reduce reliance on a single central
service but make coordination and consistent policy harder.

Choose an architecture against stated requirements: expected workload,
latency, availability, data sensitivity, operating capacity, recovery needs,
and trust boundaries. A label such as “cloud” or “peer-to-peer” does not by
itself establish security, scalability, or suitability.

## Ports, services, and sockets

A port number helps identify a transport-layer endpoint used by an application
service. A listening service accepts traffic addressed to an endpoint; a
socket is commonly used to describe an active communication endpoint or
programming interface, though terminology can vary by context. A port number
alone does not prove which program is listening, who is connecting, or whether
a request is permitted.

The slide deck includes familiar port/service examples. Treat such a table as
an aid, not a complete or current service inventory. For defensive
configuration, identify the required service and direction of communication,
then allow only the necessary traffic. Do not rely on memorizing port numbers
as a substitute for checking the actual service and policy.

## The Web as an application

The Web is one service that uses the Internet. A browser requests web resources;
HTTP describes request/response exchanges, HTML represents much of the page
content, and URLs identify resources. Keep these roles separate: the browser
is software, HTTP is a protocol, HTML is a document format, and a URL is a
resource identifier. A successful network connection does not by itself mean
the application request should be trusted or fulfilled.

### Request-tracing exercise

Imagine a browser requesting a help page from a web service:

1. Identify the user-facing application and the resource identifier.
2. Name the application protocol exchange and the kind of response expected.
3. Identify the service endpoint and the policy that permits the connection.
4. Separate successful delivery from parsing, authentication, and authorization.
5. Explain what evidence would show the page content was actually received.

This is an original exercise, not a textbook or instructor question.

## Security review prompts

For an application-layer design, ask what input is accepted and validated,
which identity is authenticated, what that identity may do, and how sensitive
data is protected and retained. Keep these questions distinct: encryption is
not authorization, a listening port is not proof of a safe service, and an
application response is not proof that its underlying data is correct.

The supplied slides flag application-layer threats and controls, but the
reviewed text extraction exposed only those headings. This guide therefore
does not attribute a detailed threat list or specific control claims to the
slides.

## Open-source cross-check

The following public references were retrieved on November 5, 2026 UTC, using
the repository's read-only inspector. They confirm these specific distinctions,
not the completeness of the chapter notes:

- [MDN's HTTP overview](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Overview)
  describes HTTP as an application-layer, client/server request-response
  protocol for fetching Web resources. [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html)
  defines HTTP as stateless; cookies can support stateful application sessions
  without making the core HTTP protocol itself stateful. This is a useful
  qualification when comparing HTTP behavior with the OSI Session layer.
- [NIST's glossary](https://csrc.nist.gov/glossary/term/authenticate) describes
  authentication as establishing or verifying identity.
  [Authorization](https://csrc.nist.gov/glossary/term/authorization) concerns
  access privileges or a decision to permit or deny access. These are separate
  questions.
- NIST defines [encryption](https://csrc.nist.gov/glossary/term/encryption?external_link=true)
  as transforming data into ciphertext. The current [TLS 1.3 specification,
  RFC 9846](https://www.rfc-editor.org/rfc/rfc9846.html), published July 2026,
  describes TLS's design goals for protecting client/server communications
  against eavesdropping, tampering, and message forgery. RFC 9846 obsoletes
  RFC 8446; the older version was not used as the current specification.

The selected pages do not independently verify every slide, the architecture
trade-offs above, or instructor terminology. Search was limited to six queries
and six selected pages across MDN, RFC Editor, and NIST; it was not an
exhaustive search of the Web. The [source record](chapter-06-source-record.json)
contains query counts, response hashes, and the unreviewed scope.

## Recall check

1. What is the difference between encoding, compression, and encryption?
2. Why can an architecture choice change network traffic and recovery needs?
3. What can a port number tell you, and what can it not tell you?
4. How do a browser, HTTP, HTML, and a URL differ?
5. Why are authentication and authorization separate checks?

Answer from memory, then compare terminology and examples with the licensed
chapter and class materials. No official answer key was supplied.
