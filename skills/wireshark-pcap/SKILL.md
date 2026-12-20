---
name: wireshark-pcap
description: Read a .pcap/.pcapng packet capture with tshark (or Wireshark GUI): conversations, protocols, suspicious traffic, follow a TCP stream, export objects
---

# Read a packet capture

## Quick answer
1. Find the file. `read_file` can't read a .pcap (it's binary): use tshark through run_command, or drop it in the lab folder. Check tshark is there: `tshark -v`. If only Wireshark's GUI is installed, give the GUI steps below instead.
2. Get the shape of it first, before any deep filter:
   - Protocols and bytes: `tshark -n -r CAP.pcapng -q -z io,phs`
   - Who talked to whom: `tshark -n -r CAP.pcapng -q -z conv,tcp` (and `conv,ip`)
   - How long, how many packets: `tshark -n -r CAP.pcapng -q -z io,stat,0`
3. Then narrow with a display filter (`-Y`) for the thing he asked about (see below).
4. Report: the main hosts, the protocols, anything odd, and the exact filter you used so he can repeat it in Wireshark.

Commands run in PowerShell through run_command, one per call; Ahmed approves each. On Windows tshark is usually `C:\Program Files\Wireshark\tshark.exe` — if `tshark` isn't found, use the full path with the call operator: `& "C:\Program Files\Wireshark\tshark.exe" -n -r CAP.pcapng ...`. Add `-n` to every read so no names are looked up on the network. This reads a capture; it never sends traffic. Never copy passwords, cookies or stream payloads into a summary: say they are there and where (frame number). A conversation list shows who talked, not proof of a beacon: say what pattern you see and what would confirm it.

## Useful tshark lines
- Only columns you want: `tshark -n -r CAP.pcapng -Y "http.request" -T fields -e frame.number -e ip.src -e http.host -e http.request.uri`
- DNS questions: `-Y "dns.flags.response==0" -T fields -e frame.time_relative -e ip.src -e dns.qry.name`
- Plain-text HTTP creds / forms: `-Y "http.request.method==POST" -T fields -e http.host -e http.file_data`
- Follow one TCP stream (reassembled): first find the id with `-T fields -e tcp.stream`, then `-q -z follow,tcp,ascii,STREAM_ID`
- TLS without keys shows only the handshake: read `tls.handshake.extensions_server_name` (SNI) for the hostnames; you cannot read the encrypted body.
- Save a smaller file for a filter: `tshark -n -r CAP.pcapng -Y "FILTER" -w subset.pcapng`

## Looking for suspicious traffic
- **Odd destinations:** many DNS queries to one domain, long random subdomains (possible tunnelling/beaconing), connections on high odd ports.
- **Beaconing:** the same src→dst pair at a steady interval; `conv,tcp` shows the repeat count and timing.
- **Clear-text secrets:** HTTP POST bodies, Basic auth (`http.authorization`), FTP/Telnet (`-Y "ftp || telnet"`).
- **Scans:** one host hitting many ports/hosts with tiny packets (SYN with no reply): `-Y "tcp.flags.syn==1 && tcp.flags.ack==0"`.
- Say what the evidence is; don't call something malware from one packet.

## Export objects (files carried over HTTP/SMB)
`tshark -n -r CAP.pcapng --export-objects http,exported\` (a NEW empty folder Ahmed approves, never his Downloads or Desktop). Treat anything exported as untrusted: never run it; hash it (`Get-FileHash`) and look it up.

## If only the Wireshark GUI is there
Tell Ahmed: File → Open the capture. Statistics → Protocol Hierarchy, then Conversations. For a stream: right-click a packet → Follow → TCP Stream. Files: File → Export Objects → HTTP. Type the same display filters above in the green bar.

## Pitfalls
- Capture filters (BPF) and display filters are different syntax; the ones here are display filters (`-Y`).
- A truncated capture (snaplen) cuts payloads; `io,phs` byte counts will look short.
- Don't paste a whole capture's packet list into the chat; summarise and give the filter.
