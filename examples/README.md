# Workflow Examples

This directory contains example workflow definitions demonstrating various features of the workflow orchestration module.

## Available Examples

### simple_linear.yaml
A straightforward linear workflow demonstrating sequential execution with agent delegation:
- Analyzes code using zen-architect agent
- Hunts for bugs using bug-hunter agent
- Creates a summary report

**Use case:** Code review automation

### conditional_flow.yaml
Demonstrates conditional routing based on node outputs:
- Checks PR size
- Routes to quick review or deep review based on size
- Conditionally adds security review
- Produces final recommendation

**Use case:** Pull request review with dynamic workflow paths

### example_agent_node.yaml
Simple example showing agent node capabilities:
- Uses an agent with bash tools to create a file
- Demonstrates tool usage within workflows
- Shows output capture

**Use case:** File operations and tool integration

### multi_type_workflow.yaml
Demonstrates all four node execution types:
- **bash**: Execute shell commands
- **python**: Run Python scripts with context access
- **ai**: Text-only LLM interactions
- **agent**: Full agent with tool access

**Use case:** Learning all node types

## Running Examples

### Using the CLI

```bash
# Run a workflow
dotrunner run examples/simple_linear.yaml

# Run with context override
dotrunner run examples/simple_linear.yaml --context '{"file_path": "src/main.py"}'

# Run without saving checkpoints
dotrunner run examples/simple_linear.yaml --no-save
```

### Using the Tool Module

When integrated with Amplifier, use the workflow tool:

```python
# Via tool invocation
result = await coordinator.invoke_tool(
    "workflow_run",
    workflow_file="examples/simple_linear.yaml",
    context={"file_path": "src/main.py"}
)
```

## Workflow Structure

All workflows follow this basic structure:

```yaml
workflow:
  name: "workflow-name"
  description: "What this workflow does"
  version: "1.0.0"  # Optional
  context:  # Optional global context
    key: value

nodes:
  - id: "node-1"
    name: "Node Name"
    prompt: "Task description with {context_var} interpolation"
    agent: "agent-name"  # Optional
    agent_mode: "ANALYZE"  # Optional
    outputs:  # Variables to extract from response
      - output_name
    next: "node-2"  # Or conditional routing

  - id: "node-2"
    name: "Next Node"
    # ... more configuration
```

## Node Types

1. **AI nodes** (default): Text-only LLM interaction
2. **Agent nodes** (`type: agent`): Full agent with tool access
3. **Bash nodes** (`type: bash`): Execute shell commands
4. **Python nodes** (`type: python`): Run Python scripts
5. **Terminal nodes** (`type: terminal`): End points

## Conditional Routing

Nodes can route based on output values:

```yaml
- id: "decision-node"
  outputs:
    - decision
  next:
    "approve": "approval-node"
    "reject": "rejection-node"
    default: "review-node"
```

## Context Variables

- Global context defined in `workflow.context`
- Node outputs automatically added to context
- Access in prompts using `{variable_name}`
- Available in Python scripts via `context` dict

## Creating Your Own Workflows

1. Start with `simple_linear.yaml` as a template
2. Define your nodes sequentially
3. Add agent specifications where needed
4. Specify outputs to pass between nodes
5. Validate with `dotrunner run <file>`

## Tips

- Use descriptive node IDs and names
- Break complex tasks into multiple nodes
- Leverage agents for specific expertise (zen-architect, bug-hunter, etc.)
- Use terminal nodes to mark end points explicitly
- Test with `--no-save` during development
