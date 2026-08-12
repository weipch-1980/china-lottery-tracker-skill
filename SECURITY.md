# Security and privacy

This project is designed for local records. Do not commit or publish:

- ticket photographs containing personal information
- identity numbers, bank-card details, payment credentials, or account tokens
- the runtime SQLite database or its WAL/SHM files
- private reports, backups, or local configuration

The repository `.gitignore` excludes normal runtime records. Review `git status` before every commit because renamed or unusually placed files may still need manual exclusion.

For a reproducible security problem, open a sanitized GitHub issue without secrets or personal lottery records. For a vulnerability that should not be public, use GitHub's private vulnerability reporting or Security Advisory interface when enabled for the repository.
