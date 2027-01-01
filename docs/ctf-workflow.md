# CTF workflow

## Before the event

- Confirm the Kali CLI is installed and `hehe --help` works.
- Confirm the VirtualBox shared folder mounts in Kali and is visible in Windows.
- Confirm the Windows worker can authenticate to the intended OpenAI API project.
- Check API credits, rate limits and model availability.
- Run a harmless small-file end-to-end test and verify the Markdown response appears under the shared root.
- Keep secrets, challenge artifacts and outputs out of Git.

## During the event

Create a fresh logical session per challenge:

```bash
hehe -n challenge.pdf -p "Read the challenge. Extract constraints, artifacts, and likely solution paths."
```

Append evidence to the current challenge:

```bash
hehe -s extracted_strings.txt suspicious.bin -p "Correlate these artifacts with the challenge brief."
```

For long instructions:

```bash
hehe -s evidence.pcap --prompt-file ./analysis-instructions.txt
```

Check queue state:

```bash
hehe --status
hehe --sessions
```

Read the generated Markdown response from the shared `responses/` directory.

## Operational caution

Do not assume a failed network call is safe to replay. Inspect job state first. A response may have been created even when the local client did not receive it. API costs are usage-based.
