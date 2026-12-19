# Engineering Workflows

Use these sources when implementing, testing, reviewing, or shipping software.
Select one or a small number of task-specific skills; the catalogs overlap.

## addyosmani/agent-skills

Source: <https://github.com/addyosmani/agent-skills>

Best fit: a structured engineering lifecycle: define requirements, specify,
plan, implement in slices, verify, review, improve performance, and ship. Look
for skills covering spec-driven development, frontend engineering, testing,
code review, and web performance. Its workflow commands and skills are related
but separate; read the repository's current setup guide before invoking them.

Use when a task needs a repeatable process from idea to reviewed change, or when
an agent is skipping planning, verification, or quality review. Keep the plan
proportional to the requested change.

## wshobson/agents

Source: <https://github.com/wshobson/agents>

Best fit: composable plugin architecture and focused technical specialists.
Browse its plugin catalog and select the relevant agent, skill, or command for
the language or domain (for example frontend, backend, testing, data, or
security). The repository is structured as related components; installing a
plugin may add more than one component, while skills-only installation is also
documented. Check the current harness guide for Codex compatibility.

Use when a task benefits from a narrowly scoped specialist or when studying how
to organize reusable agent capabilities into plugins.

## affaan-m/ECC

Source: <https://github.com/affaan-m/ECC>

Best fit: coding-agent workflows, project conventions, reusable skills, agents,
hooks, and tooling. The repository has evolved and renamed; inspect its current
README and migration notes rather than relying on old setup commands or the
former `everything-claude-code` name.

Use when comparing agent workflow patterns or looking for engineering-focused
guidance. Treat configuration and hooks as executable behavior: inspect what
they do before adopting them in this project.

## sickn33/agentic-awesome-skills

Source: <https://github.com/sickn33/agentic-awesome-skills>

Best fit: discovering a focused playbook across broad domains. Search by the
actual task and inspect the full candidate `SKILL.md` plus linked resources.
The catalog includes material from multiple authors; check the individual
skill's attribution and license, which may differ from the catalog tooling.

Use it as a search-and-selection source when the other collections do not fit.
Do not assume a skill has been installed just because it appears in the index.

## Selection notes

- For an ordinary code edit, load only guidance that changes the implementation
  or verification decisions; do not bring in several overlapping playbooks.
- Confirm the chosen instructions match this repository's stack and the user's
  requested scope.
- Follow explicit project instructions and user requirements over generic
  defaults from an external skill.
- Verify the relevant behavior with the checks appropriate to the task and
  report which checks actually ran.
