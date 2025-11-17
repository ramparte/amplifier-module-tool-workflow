"""
Basic tests for workflow module functionality.
"""

import pytest
from pathlib import Path
from amplifier_module_tool_workflow.workflow import Workflow, Node
from amplifier_module_tool_workflow.context import interpolate, extract_variables


def test_workflow_creation():
    """Test basic workflow creation"""
    workflow = Workflow(
        name="test-workflow",
        description="Test workflow",
        nodes=[
            Node(id="node1", name="Node 1", prompt="Test prompt"),
            Node(id="node2", name="Node 2", prompt="Test prompt 2")
        ]
    )
    
    assert workflow.name == "test-workflow"
    assert len(workflow.nodes) == 2
    assert workflow.get_node("node1").name == "Node 1"


def test_workflow_validation():
    """Test workflow validation"""
    # Valid workflow
    workflow = Workflow(
        name="test",
        description="Test",
        nodes=[Node(id="n1", name="N1", prompt="Test")]
    )
    errors = workflow.validate()
    assert len(errors) == 0
    
    # Invalid - duplicate IDs
    workflow = Workflow(
        name="test",
        description="Test",
        nodes=[
            Node(id="n1", name="N1", prompt="Test"),
            Node(id="n1", name="N2", prompt="Test2")
        ]
    )
    errors = workflow.validate()
    assert len(errors) > 0
    assert "Duplicate" in errors[0]


def test_context_interpolation():
    """Test context variable interpolation"""
    template = "Hello {name}, you have {count} items"
    context = {"name": "World", "count": 5}
    
    result = interpolate(template, context)
    assert result == "Hello World, you have 5 items"


def test_extract_variables():
    """Test variable extraction from templates"""
    template = "Use {var1} and {var2} for {var1}"
    variables = extract_variables(template)
    
    assert "var1" in variables
    assert "var2" in variables
    assert len(variables) == 2


def test_node_creation():
    """Test node creation with various configurations"""
    # Basic node
    node = Node(id="test", name="Test Node", prompt="Test")
    assert node.id == "test"
    assert node.agent is None
    
    # Agent node
    node = Node(
        id="test",
        name="Test",
        prompt="Test",
        agent="zen-architect",
        agent_mode="ANALYZE"
    )
    assert node.agent == "zen-architect"
    assert node.agent_mode == "ANALYZE"


def test_workflow_from_yaml(tmp_path):
    """Test loading workflow from YAML file"""
    yaml_content = """
workflow:
  name: test-workflow
  description: Test workflow

nodes:
  - id: node1
    name: Node 1
    prompt: Test prompt
    outputs:
      - result
    next: node2
  
  - id: node2
    name: Node 2
    prompt: Use {result}
    type: terminal
"""
    
    yaml_file = tmp_path / "test.yaml"
    yaml_file.write_text(yaml_content)
    
    workflow = Workflow.from_yaml(yaml_file)
    assert workflow.name == "test-workflow"
    assert len(workflow.nodes) == 2
    assert workflow.nodes[0].next == "node2"
