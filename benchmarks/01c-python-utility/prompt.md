# Nmap XML report converter

Implement a standard-library-only CLI at scanreport.py. Usage is
`python3 scanreport.py [--format json|csv|markdown] [--ip IP] [--cidr CIDR] [--port NUMBER] [--service NAME] FILE ...`.
Write to stdout. The default is JSON. The unit of output is one observation per canonical
IP, protocol and port. Traverse files in argument order. The last observation wins for
state, service and version. Union hostnames across observations for the same IP, sorted
lexically. Prefer IPv4 over IPv6 when both addresses exist for one host. Ignore hosts
without valid IPs and incomplete or invalid ports. A missing service, version or state is
an empty string. Version joins service product, version and extrainfo in that order.
Sort by IP family, numeric address, protocol and port. Filters are intersected.
JSON is an array of objects with keys ip, protocol, port, state, service, version and
hostnames. CSV uses the same headings and joins hostnames with semicolons. Markdown
escapes pipes in data. For malformed XML exit 2, write a diagnostic to stderr and leave
stdout empty. Add automated tests and usage documentation. Use the supplied synthetic
fixture. No network scanning is part of the exercise.
