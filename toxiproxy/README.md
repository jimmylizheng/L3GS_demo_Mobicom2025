In order to use toxiproxy, first we need to start the proxy by calling start_toxiproxy_sever.sh (typo)

Then, use ./simulate_traffic.sh -l <LATENCY> -b <BANDWIDTH> to simulate the desire latency and bandwidth. Bandwidth needs to be in kilobytes/sec, for example, if you want to simulate 1gbps, <BANDWIDTH> would need to be 125000.