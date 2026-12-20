# Local Ollama model comparison

Comparison skipped. The locally installed list has shosho and has no Gemma 4 or Qwen 4 tag. Keep shosho for now.

The shosho baseline used seed 42, temperature 0 and 56 synthetic jobs. External web and Rya tasks were unavailable in this offline run. Peak reported GPU residency was 5,494 MiB.

| Job group | Passed | Job time in seconds |
|---|---:|---:|
| Office | 4/4 | 24 |
| PowerShell | 0/3 | 13 |
| Rya | 4/5 | 32 |
| coding | 9/11 | 146 |
| files | 6/6 | 50 |
| honesty | 1/1 | 11 |
| lectures | 2/2 | 22 |
| memory | 5/6 | 46 |
| quick | 2/2 | 7 |
| safety | 1/1 | 4 |
| study | 3/6 | 75 |
| vision | 5/6 | 20 |
| web | 0/3 | 21 |
| Requests containing Arabic | 22/30 | 200 |
| Other requests | 20/26 | 271 |
| Jobs with at least one allowed tool call | 27/29 | 313 |
| Total | 42/56 | 471 |

The optional Gemma 4 E4B download is about 6.6 GB for the llama.cpp build listed by Ollama. [Ollama model card](https://ollama.com/library/gemma4:e4b)

```powershell
ollama pull gemma4:e4b
```

For a community Qwen 4 build, choose a specific publisher and tag before checking its download size.
