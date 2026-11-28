# PUBLIC SYNTHETIC TLS TEST IDENTITY

`localhost.key` is deliberately public, generated solely for the loopback TLS conformance tests.
It is not a site/node/account credential and must never be used outside this reference harness.
`localhost.crt` is self-signed for localhost/127.0.0.1; tests trust it only in explicitly constructed
test SSL contexts. Production HTTPS/WSS uses the normal system CA validation and has no bypass.
These fixtures let the default tests exercise actual TLS without OpenSSL installed or downloads.
