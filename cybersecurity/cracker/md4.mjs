// Pure-JS MD4 (RFC 1320). Node's OpenSSL 3 build no longer exposes md4, but it
// is required to compute NTLM hashes (NTLM = MD4 of the UTF-16LE password),
// which are one of the most common real-world cracking targets. Implemented
// from the RFC so the cracker has no native dependency.

const rotl = (x, s) => ((x << s) | (x >>> (32 - s))) >>> 0;
const F = (x, y, z) => (x & y) | (~x & z);
const G = (x, y, z) => (x & y) | (x & z) | (y & z);
const H = (x, y, z) => x ^ y ^ z;

export function md4(message) {
  if (!Buffer.isBuffer(message)) throw new Error("md4 expects a Buffer");
  const bitLen = message.length * 8;
  const padded = Buffer.alloc((Math.floor((message.length + 8) / 64) + 1) * 64);
  message.copy(padded);
  padded[message.length] = 0x80;
  padded.writeUInt32LE(bitLen >>> 0, padded.length - 8);
  padded.writeUInt32LE(Math.floor(bitLen / 0x100000000) >>> 0, padded.length - 4);

  let a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
  const X = new Array(16);

  for (let offset = 0; offset < padded.length; offset += 64) {
    for (let i = 0; i < 16; i++) X[i] = padded.readUInt32LE(offset + i * 4);
    let a = a0, b = b0, c = c0, d = d0;

    const ff = (w, x, y, z, k, s) => rotl((w + F(x, y, z) + X[k]) >>> 0, s);
    a = ff(a, b, c, d, 0, 3); d = ff(d, a, b, c, 1, 7); c = ff(c, d, a, b, 2, 11); b = ff(b, c, d, a, 3, 19);
    a = ff(a, b, c, d, 4, 3); d = ff(d, a, b, c, 5, 7); c = ff(c, d, a, b, 6, 11); b = ff(b, c, d, a, 7, 19);
    a = ff(a, b, c, d, 8, 3); d = ff(d, a, b, c, 9, 7); c = ff(c, d, a, b, 10, 11); b = ff(b, c, d, a, 11, 19);
    a = ff(a, b, c, d, 12, 3); d = ff(d, a, b, c, 13, 7); c = ff(c, d, a, b, 14, 11); b = ff(b, c, d, a, 15, 19);

    const gg = (w, x, y, z, k, s) => rotl((w + G(x, y, z) + X[k] + 0x5a827999) >>> 0, s);
    a = gg(a, b, c, d, 0, 3); d = gg(d, a, b, c, 4, 5); c = gg(c, d, a, b, 8, 9); b = gg(b, c, d, a, 12, 13);
    a = gg(a, b, c, d, 1, 3); d = gg(d, a, b, c, 5, 5); c = gg(c, d, a, b, 9, 9); b = gg(b, c, d, a, 13, 13);
    a = gg(a, b, c, d, 2, 3); d = gg(d, a, b, c, 6, 5); c = gg(c, d, a, b, 10, 9); b = gg(b, c, d, a, 14, 13);
    a = gg(a, b, c, d, 3, 3); d = gg(d, a, b, c, 7, 5); c = gg(c, d, a, b, 11, 9); b = gg(b, c, d, a, 15, 13);

    const hh = (w, x, y, z, k, s) => rotl((w + H(x, y, z) + X[k] + 0x6ed9eba1) >>> 0, s);
    a = hh(a, b, c, d, 0, 3); d = hh(d, a, b, c, 8, 9); c = hh(c, d, a, b, 4, 11); b = hh(b, c, d, a, 12, 15);
    a = hh(a, b, c, d, 2, 3); d = hh(d, a, b, c, 10, 9); c = hh(c, d, a, b, 6, 11); b = hh(b, c, d, a, 14, 15);
    a = hh(a, b, c, d, 1, 3); d = hh(d, a, b, c, 9, 9); c = hh(c, d, a, b, 5, 11); b = hh(b, c, d, a, 13, 15);
    a = hh(a, b, c, d, 3, 3); d = hh(d, a, b, c, 11, 9); c = hh(c, d, a, b, 7, 11); b = hh(b, c, d, a, 15, 15);

    a0 = (a0 + a) >>> 0; b0 = (b0 + b) >>> 0; c0 = (c0 + c) >>> 0; d0 = (d0 + d) >>> 0;
  }

  const out = Buffer.alloc(16);
  out.writeUInt32LE(a0, 0); out.writeUInt32LE(b0, 4); out.writeUInt32LE(c0, 8); out.writeUInt32LE(d0, 12);
  return out;
}

export function ntlm(password) {
  if (typeof password !== "string") throw new Error("ntlm expects a string password");
  return md4(Buffer.from(password, "utf16le")).toString("hex");
}
