# Measured local performance

On Windows 11, Python 3.14.4, 12 logical AMD64 processors, a loopback Waitress process with eight workers and an 80-connection limit served the public dashboard from disposable SQLite. Ten percent of the fictional reports were linked to one verified incident. One wave starts one independent TCP request per concurrent client. Success requires HTTP 200 and rendered map markup. Times include waiting, HTML and connection setup. Functional suites also ran on this workstation. These are short-burst measurements, not sustained production capacity.

| Emergency reports | 10 clients p95 | 50 clients p95 | 100 clients p95 | 500 clients p95 | 500-client error rate |
|---:|---:|---:|---:|---:|---:|
| 100 | 225 ms | 318 ms | 653 ms | 20.54 s | 44.4% |
| 1,000 | 75 ms | 365 ms | 853 ms | 20.54 s | 44.4% |
| 10,000 | 245 ms | 1.15 s | 2.56 s | 15.55 s | 44.4% |

All 10-, 50- and 100-client waves returned complete dashboard pages. At 500 clients, 222 of 500 attempts failed at each size. The runner stops increasing concurrency after an error or a p95 above five seconds; it skipped 1,000 at all three sizes. Waitress recorded that its connection limit had been reached. An initial backlog of 128 produced 294 failed requests at each size. Using Waitress's default 1,024 backlog reduced failures. These runs do not isolate the operating system, client, listener and database contributions. The dashboard also does more aggregation as linked request count grows. Deployment for these bursts remains blocked pending staging measurements. [Final timings, mean, median, p95, throughput and errors](results/load.json) · [Initial trial](results/load-backlog128.json)

A separate 20-sample SQLite measurement used one report, one eligible worker and one stock lot. Median ranking time was 2.98 ms (one SQL statement), stock recommendation 5.02 ms (three), and signed-in authority HTML 30.17 ms (eleven). Median recorded SQL execution times were 0.63, 1.74 and 8.58 ms respectively. Warm inference on an unseen category took a median 15.88 ms over 30 samples. Single-pair duplicate comparisons ranged from 0.22 to 17.91 ms, including the first call. This does not characterize duplicate scanning against large active queues. [Service measurements](results/operations.json) · [Model measurements](results/ml.json)

Increasing the connection limit to 400 on the same eight-worker test server allowed every 500-client wave to receive a complete page. The 500-client p95 was 3.25 seconds at 100 reports, 4.05 seconds at 1,000 reports and 11.54 seconds at 10,000 reports. The first two sizes qualified for the 1,000-client stage. Both then lost 402 of 1,000 requests. The five-second guard stopped the largest dataset at 500 clients. These are test-server settings. Production settings require their own measurements. [400-connection trial](results/load-400-connections.json)

A separate 80-connection rerun measured a peak working set of 150,835,200 bytes (143.85 MiB) for the Python process hosting both the client and the server, including SQLite and the fixtures. Independent server memory and browser memory were not measured. [Memory trial](results/load-memory.json)

Reproduce with `python -m tests.qa.load`, `python -m tests.qa.load --connections 400` and `python -m tests.qa.operations`. The load runner creates its own loopback service with no external target option. Use a dedicated staging host for sustained, mixed-role traffic, larger worker pools, PostgreSQL load profiles and separate client/server memory profiling.
