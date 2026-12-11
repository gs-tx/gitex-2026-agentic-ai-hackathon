# Project steering: AWS Agentic AI Hackathon (Future Vision)

We are building an agentic AI solution with the Strands Agents SDK and the Amazon Bedrock AgentCore CLI (version 1.6.0), starting from a workshop starter kit.

## Rules

- Always look up current AWS, AgentCore and Strands documentation with the MCP tools before writing code, rather than relying on prior knowledge.
- Python uses type hints and short explanatory comments.
- Agent tools use the Strands `@tool` decorator pattern.
- All AWS operations target `us-west-2`.
- AWS CLI commands include the `--no-cli-pager` option.
- Deploy with `agentcore deploy --skip-bootstrap`; the account is already CDK-bootstrapped.
- Read resource identifiers (table names, Knowledge Base id, bucket, topic) from SSM Parameter Store under `/app/workshop/`; never hardcode an ARN.
- Keep code minimal and focused on the demo scenario: happy path only, no edge-case handling unless asked.
- Terminal commands are written for Git Bash on Windows.

## Security

- Never read, print or commit AWS credentials, `.env` files, `agentcore/.env.local`, `cognito_config.json` or `web-ui/web_config.json`.
- Credentials come from the AWS profile; do not ask for keys in chat.
- No tunnels or public endpoints; web UIs bind to 127.0.0.1 only.