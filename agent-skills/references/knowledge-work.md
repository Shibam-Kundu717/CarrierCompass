# Knowledge Work and Broad Skill Discovery

Use these sources for cross-functional business workflows, repeatable document
work, domain-specific task handling, or finding a specialist playbook.

## Anthropic Knowledge Work Plugins

Source: <https://github.com/anthropics/knowledge-work-plugins>

The repository organizes role-based plugins for areas such as productivity,
product management, sales, marketing, customer support, legal, finance, data,
enterprise search, and research. A plugin can combine skills, commands,
connectors, and sub-agents. Connector availability and plugin support depend on
the agent host and its configured accounts.

Use when a task maps to one of these work functions and a repeatable workflow is
useful. Inspect the role's README, its skills, connector requirements, and
local customization guidance. A connector instruction does not itself grant
access to an account or authorize sending data to an external service.

For legal, financial, tax, compliance, or similarly consequential outputs,
treat generated work as a draft for qualified review. Check the source's
jurisdiction and assumptions before relying on it.

## Agency Agents

Source: <https://github.com/msitarzewski/agency-agents>

Use its role-based agent definitions for framing a task or generating a
specialist checklist. Read [`design-and-creative.md`](design-and-creative.md)
for selection guidance and scope limits.

## Agentic Awesome Skills

Source: <https://github.com/sickn33/agentic-awesome-skills>

Use this broad catalog to locate a focused skill when the task is not covered
by a more directly targeted source. Search by task and inspect the full skill
before using it. Confirm the upstream's current install flow, author
attribution, license, and whether any optional tooling or network access is
required.

## Workflow

1. Translate the request into a concrete deliverable and identify the intended
   audience, format, and constraints.
2. Select a single role or skill that addresses the actual work.
3. Read its instructions and referenced templates; adapt them to the facts and
   sources available in this project.
4. Mark assumptions and gaps instead of inventing company policy, legal rules,
   financial data, or connector access.
5. Review the result for accuracy, confidentiality, and usability before
   presenting it.
