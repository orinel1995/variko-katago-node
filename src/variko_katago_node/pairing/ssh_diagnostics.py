"""Streaming phrase matcher retaining only fixed-pattern positions and technical codes."""

PATTERNS = (
    (b"host key verification failed", "ssh_host_key_mismatch", 90),
    (b"remote host identification has changed", "ssh_host_key_mismatch", 90),
    (b"permission denied (publickey", "ssh_authentication_rejected", 80),
    (b"no more authentication methods", "ssh_authentication_rejected", 80),
    (b"unprotected private key file", "ssh_identity_permissions", 95),
    (b"bad permissions", "ssh_identity_permissions", 95),
    (b"invalid format", "ssh_identity_unusable", 95),
    (b"could not resolve hostname", "ssh_resolution_failed", 70),
    (b"connection timed out", "ssh_connect_timeout", 60),
    (b"operation timed out", "ssh_connect_timeout", 60),
    (b"connection refused", "ssh_connection_refused", 50),
    (b"administratively prohibited", "ssh_forward_rejected", 85),
    (b"cannot listen to port", "ssh_forward_rejected", 85),
    (b"address already in use", "ssh_forward_rejected", 85),
    (b"port forwarding failed", "ssh_forward_rejected", 85),
    (b"open failed: connect failed:", "ssh_remote_unreachable", 88),
    (b"not responding", "ssh_keepalive_lost", 65),
)


class SSHClassifier:
    def __init__(self):
        self.positions = [0] * len(PATTERNS)
        self.code, self.priority = None, 0
        self.authenticated = False
        self.auth_prefix = 0

    def feed(self, chunk):
        for offset in range(0, len(chunk), 4096):
            data = chunk[offset : offset + 4096].lower()
            authenticated = b"authenticated to "
            auth_candidate = authenticated[: self.auth_prefix] + data
            if authenticated in auth_candidate:
                self.authenticated = True
            size = min(len(authenticated) - 1, len(auth_candidate))
            while size and not auth_candidate.endswith(authenticated[:size]):
                size -= 1
            self.auth_prefix = size
            for index, (pattern, code, priority) in enumerate(PATTERNS):
                # The only carried prefix is part of a fixed public phrase, never raw stderr.
                candidate = pattern[: self.positions[index]] + data
                if pattern in candidate and priority >= self.priority:
                    self.code, self.priority = code, priority
                length = min(len(pattern) - 1, len(candidate))
                while length and not candidate.endswith(pattern[:length]):
                    length -= 1
                self.positions[index] = length
