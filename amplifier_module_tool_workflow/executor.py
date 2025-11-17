"""
Node executor for workflow execution.

Executes individual workflow nodes using coordinator for agent delegation.
"""

import asyncio
import logging
import time
from typing import Any

from .context import ContextError
from .context import interpolate
from .state import NodeResult
from .workflow import Node

logger = logging.getLogger(__name__)


class NodeExecutor:
    """Executes workflow nodes using coordinator for agent delegation"""

    def __init__(self, coordinator):
        """Initialize executor with coordinator for agent spawning.
        
        Args:
            coordinator: Amplifier coordinator instance for spawning agents
        """
        self.coordinator = coordinator
        self.logger = logging.getLogger(__name__)

    async def execute(self, node: Node, context: dict[str, Any]) -> NodeResult:
        """Execute node based on type."""
        start_time = time.time()

        # Determine node type
        node_type = node.type or "ai"

        # Special handling for terminal nodes
        if node_type == "terminal":
            return NodeResult(
                node_id=node.id,
                status="success",
                outputs={},
                raw_response="Terminal node",
                execution_time=0.0,
            )

        # Route to appropriate executor
        executors = {
            "bash": self._execute_bash,
            "python": self._execute_python,
            "ai": self._execute_ai,
            "agent": self._execute_agent,
        }

        executor = executors.get(node_type)
        if not executor:
            return NodeResult(
                node_id=node.id,
                status="failed",
                outputs={},
                raw_response="",
                error=f"Unknown node type: {node_type}",
                execution_time=time.time() - start_time,
            )

        # Execute with retry support
        max_attempts = max(1, node.retry_on_failure)
        last_error = None

        for attempt in range(max_attempts):
            try:
                if attempt > 0:
                    self.logger.info(f"Retrying node {node.id} (attempt {attempt + 1}/{max_attempts})")

                # Execute based on type
                response = await executor(node, context)

                # Extract outputs based on response type
                if isinstance(response, dict):
                    # Python nodes can return dict directly
                    outputs = response
                else:
                    # String responses need extraction
                    outputs = self._extract_outputs(str(response), node.outputs)

                return NodeResult(
                    node_id=node.id,
                    status="success",
                    outputs=outputs,
                    raw_response=str(response) if not isinstance(response, str) else response,
                    execution_time=time.time() - start_time,
                )

            except ContextError as e:
                # Handle missing context variables - don't retry for these
                self.logger.error(f"Context error in node {node.id}: {e}")
                return NodeResult(
                    node_id=node.id,
                    status="failed",
                    outputs={},
                    raw_response="",
                    error=f"Missing required variables: {e.missing_vars}",
                    execution_time=time.time() - start_time,
                )

            except Exception as e:
                # Handle all other errors - retry if configured
                last_error = e
                if attempt < max_attempts - 1:
                    self.logger.warning(f"Execution error in node {node.id}, will retry: {e}")
                    await asyncio.sleep(2**attempt)  # Exponential backoff
                else:
                    self.logger.error(f"Execution error in node {node.id} after {max_attempts} attempts: {e}")

        # All retries failed
        return NodeResult(
            node_id=node.id,
            status="failed",
            outputs={},
            raw_response="",
            error=str(last_error),
            execution_time=time.time() - start_time,
        )

    def _interpolate_prompt(self, template: str, context: dict[str, Any]) -> str:
        """Interpolate context variables into prompt"""
        return interpolate(template, context)

    async def _execute_bash(self, node: Node, context: dict[str, Any]) -> str:
        """Execute bash command via coordinator bash tool.
        
        Note: This requires the bash tool to be available in the coordinator.
        For simplicity, we'll use Python's subprocess as a fallback.
        """
        if not hasattr(node, 'command') or not node.command:
            raise ValueError("Bash node requires 'command' field")

        # Interpolate context variables into command
        command = self._interpolate_prompt(node.command, context)

        # For now, use subprocess directly
        # In a full implementation, this would call coordinator's bash tool
        import subprocess
        
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=300,  # 5 minute timeout
        )

        if result.returncode != 0:
            raise RuntimeError(f"Command failed (exit {result.returncode}): {result.stderr}")

        return result.stdout

    async def _execute_python(self, node: Node, context: dict[str, Any]) -> dict:
        """Execute Python script with context access."""
        if not hasattr(node, 'script') or not node.script:
            raise ValueError("Python node requires 'script' field")

        # Create execution namespace with context
        namespace = {
            "context": context,
            "json": __import__("json"),
            "Path": __import__("pathlib").Path,
        }

        try:
            # Execute script
            exec(node.script, namespace)

            # Get return value if script defined _result
            if "_result" in namespace:
                return namespace["_result"]

            # Otherwise, extract variables matching output names
            outputs = {}
            for name in node.outputs:
                if name in namespace:
                    outputs[name] = namespace[name]

            return outputs if outputs else {}

        except Exception as e:
            raise RuntimeError(f"Python script execution failed: {e}")

    async def _execute_ai(self, node: Node, context: dict[str, Any]) -> str:
        """Execute with AI using coordinator (no specific agent)."""
        # Interpolate prompt
        prompt = self._interpolate_prompt(node.prompt, context)

        # Add output format instructions
        if node.outputs:
            output_instructions = "\n\nIMPORTANT: Include these outputs in your response:\n"
            for name in node.outputs:
                output_instructions += f"- {name}: <value>\n"
            prompt += output_instructions

        # Use coordinator to spawn a generic agent (or use default AI)
        # For AI nodes without specific agent, we can use a simple text mode
        result = await self.coordinator.spawn_agent(
            agent_name=None,  # No specific agent means default AI
            instruction=prompt,
            mode="EXECUTE"
        )

        # Extract text response
        if hasattr(result, "text"):
            return result.text
        elif hasattr(result, "content"):
            return result.content
        return str(result)

    async def _execute_agent(self, node: Node, context: dict[str, Any]) -> str:
        """Execute with specific agent using coordinator.
        
        This is the KEY modification - use coordinator instead of subprocess.
        """
        # Interpolate prompt
        prompt = self._interpolate_prompt(node.prompt, context)

        # Add output format instructions
        if node.outputs:
            output_instructions = "\n\nIMPORTANT: Include these outputs in your response:\n"
            for name in node.outputs:
                output_instructions += f"- {name}: <value>\n"
            prompt += output_instructions

        # Determine agent name
        agent_name = node.agent or "developer-expertise:modular-builder"
        
        # Determine mode
        mode = node.agent_mode or "EXECUTE"

        # Use coordinator to spawn agent
        self.logger.info(f"Spawning agent '{agent_name}' with mode '{mode}'")
        
        try:
            result = await self.coordinator.spawn_agent(
                agent_name=agent_name,
                instruction=prompt,
                mode=mode
            )

            # Extract text response
            if hasattr(result, "text"):
                return result.text
            elif hasattr(result, "content"):
                return result.content
            return str(result)
            
        except Exception as e:
            self.logger.error(f"Agent spawn failed: {e}")
            raise RuntimeError(f"Failed to execute agent {agent_name}: {e}")

    def _extract_outputs(self, response: str, output_names: list[str]) -> dict[str, Any]:
        """Extract named outputs from AI response using simple pattern matching"""
        if not output_names:
            return {}

        outputs = {}

        # Try JSON first if response looks like JSON
        try:
            import json
            parsed = json.loads(response)
            if isinstance(parsed, dict):
                for name in output_names:
                    if name in parsed:
                        outputs[name] = parsed[name]
        except Exception:
            pass

        # Pattern matching: "name: value" format
        for line in response.split("\n"):
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            key = key.strip()
            if key in output_names and key not in outputs:
                outputs[key] = value.strip()

        # Fill missing outputs with empty string
        for name in output_names:
            outputs.setdefault(name, "")

        return outputs
