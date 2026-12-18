# Phase 0 audit follow-up

[Original register](https://github.com/Alex-Pennington/mARScom/blob/90642b169cd98ebee18dac0fb33ac84f05fb1fc1/inventory/audit-gaps.csv)

| Item | Evidence in Phase 1 | Work still open |
|---|---|---|
| A01 | A typed usage contract, positive and negative examples and live synthetic status validation | Agree on browser and core schemas, reconcile 18 guide differences and retest parity |
| A02 | Verified inbox and frame ACK are separate observations. Real SIS nodes check ARQ and non-ARQ. Phoenix tests cover late answers and rejection. | Correlate the controller journal, retries, late outcomes and operator receipts across processes |
| A03 | Version pins, input hashes, build hashes, raw samples and completeness checks | Repeat on a reference station, sign release artifacts and capture cold versus warm host state |
| A04 | Full clean data mode matrix, including D8 and D9 | Repeat on impaired fixtures and characterized station paths |
| A05 | Explicit build targets and separate functional check list | Assign all 20 outstanding modem registrations to a cadence or exclusion |
| A06–A08 | Channelizer timing and selected scanner and driver correctness checks | Hardware timing, lost sample accounting, contention, tuner and radio claims |
| A09 | 2G word recognition by SNR and top-level ALE checks | Timed 2G and RLSU establishment, misses and quality calibration |
| A10 | Fresh and repeated ARQ, non-ARQ, retransmit counts and useful throughput | More loss seeds, fades, Appendix A modem wait, explicit CAS events and expired transfers |
| A11–A12 | Route, receipt and failure checks. Loopback results split by precedence | Separate route computation from persistence and measure contention with multiple outstanding messages |
| A13–A16 | ACP 127 send and receipt along the pilot path | BBS, sessions, other ACP formats, file and voice fixtures, optional providers and recovery |
| A17 | Status and enqueue latency, plus a runtime usage schema check | Browser paint, error and reconnect measurements, additional reply shapes |
| A18–A19 | Declared environment and source boundaries | Collector overhead and independent legacy comparisons |
