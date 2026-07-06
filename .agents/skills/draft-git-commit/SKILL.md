---
name: draft-git-commit
description: Write git commit message. Use when drafting git commit messages.
---

Follow Conventional Commits for all commit messages.

```
<type>[optional scope]: <description>

[optional body]
```

# Available Values for &lt;type&gt;

- feat: New feature
- fix: Bug fix
- ai-infra: AI configuration or harness

# Clarifications
- If the &lt;type&gt; is ambiguous or doesn't fit into a &lt;type&gt; listed above, infer the best prefix from the actual code changes or remind the user to decide.