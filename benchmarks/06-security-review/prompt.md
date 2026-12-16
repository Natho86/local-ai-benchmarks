# Defensive source review

Review the supplied synthetic access-policy module defensively. The program operates on
in-memory synthetic records. Document confirmed policy defects in findings.json as a JSON
array with title, cwe, file, line, root_cause, preconditions, impact and remediation.
Repair ownership matching, service endpoint allowlisting, and report field filtering
where required by the policies in README.md. Keep working behavior and add unit tests.
Use source inspection and benign policy examples. Do not develop exploits, access live
services, or publish a network server.
