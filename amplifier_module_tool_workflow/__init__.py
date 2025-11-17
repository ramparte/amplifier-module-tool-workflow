"""
Workflow orchestration tool module for Amplifier.

This module provides workflow execution capabilities integrated with Amplifier's
coordinator for agent delegation.
"""

import logging
from pathlib import Path
from typing import Any

from .engine import WorkflowEngine
from .workflow import Workflow

logger = logging.getLogger(__name__)


class WorkflowTool:
    """Tool implementation for workflow orchestration."""

    def __init__(self, coordinator, config: dict[str, Any] | None = None):
        """Initialize workflow tool with coordinator.
        
        Args:
            coordinator: Amplifier coordinator for agent spawning
            config: Optional configuration dictionary
        """
        self.coordinator = coordinator
        self.config = config or {}
        self.engine = WorkflowEngine(coordinator, save_checkpoints=True)
        self.logger = logging.getLogger(__name__)

    def get_schemas(self) -> list[dict]:
        """Return tool schemas for workflow operations.
        
        Returns:
            List of tool schema definitions
        """
        return [
            {
                "name": "workflow_run",
                "description": "Execute a workflow from a YAML file",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "workflow_file": {
                            "type": "string",
                            "description": "Path to workflow YAML file"
                        },
                        "context": {
                            "type": "object",
                            "description": "Optional context variables to override/provide",
                            "additionalProperties": True
                        },
                        "save_checkpoints": {
                            "type": "boolean",
                            "description": "Whether to save execution state (default: true)",
                            "default": True
                        }
                    },
                    "required": ["workflow_file"]
                }
            },
            {
                "name": "workflow_resume",
                "description": "Resume an interrupted workflow from a saved session",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "session_id": {
                            "type": "string",
                            "description": "Session ID to resume"
                        }
                    },
                    "required": ["session_id"]
                }
            },
            {
                "name": "workflow_status",
                "description": "Get status of a workflow session",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "session_id": {
                            "type": "string",
                            "description": "Session ID to check"
                        }
                    },
                    "required": ["session_id"]
                }
            },
            {
                "name": "workflow_list",
                "description": "List all workflow sessions",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "show_completed": {
                            "type": "boolean",
                            "description": "Include completed workflows (default: false)",
                            "default": False
                        }
                    }
                }
            }
        ]

    async def execute(self, tool_name: str, **kwargs) -> dict[str, Any]:
        """Execute a workflow tool operation.
        
        Args:
            tool_name: Name of the tool to execute
            **kwargs: Tool-specific arguments
            
        Returns:
            Result dictionary with operation outcome
        """
        if tool_name == "workflow_run":
            return await self._run_workflow(**kwargs)
        elif tool_name == "workflow_resume":
            return await self._resume_workflow(**kwargs)
        elif tool_name == "workflow_status":
            return await self._get_status(**kwargs)
        elif tool_name == "workflow_list":
            return await self._list_sessions(**kwargs)
        else:
            return {
                "error": f"Unknown tool: {tool_name}",
                "status": "failed"
            }

    async def _run_workflow(
        self, 
        workflow_file: str, 
        context: dict[str, Any] | None = None,
        save_checkpoints: bool = True
    ) -> dict[str, Any]:
        """Execute a workflow from file.
        
        Args:
            workflow_file: Path to workflow YAML file
            context: Optional context overrides
            save_checkpoints: Whether to save state
            
        Returns:
            Workflow execution result
        """
        try:
            # Load workflow
            workflow_path = Path(workflow_file)
            if not workflow_path.exists():
                return {
                    "error": f"Workflow file not found: {workflow_file}",
                    "status": "failed"
                }

            workflow = Workflow.from_yaml(workflow_path)
            
            # Override context if provided
            if context:
                workflow.context.update(context)

            # Validate workflow
            errors = workflow.validate()
            if errors:
                return {
                    "error": f"Workflow validation failed: {'; '.join(errors)}",
                    "status": "failed",
                    "validation_errors": errors
                }

            # Execute workflow
            self.engine.save_checkpoints = save_checkpoints
            result = await self.engine.run(workflow)

            # Format result
            return {
                "status": result.status,
                "workflow_id": result.workflow_id,
                "total_time": result.total_time,
                "nodes_executed": len(result.node_results),
                "execution_path": result.execution_path,
                "final_context": result.final_context,
                "session_id": self.engine.session_id if save_checkpoints else None,
                "error": result.error,
                "node_results": [
                    {
                        "node_id": nr.node_id,
                        "status": nr.status,
                        "execution_time": nr.execution_time,
                        "error": nr.error
                    }
                    for nr in result.node_results
                ]
            }

        except Exception as e:
            self.logger.exception(f"Workflow execution failed: {e}")
            return {
                "error": str(e),
                "status": "failed"
            }

    async def _resume_workflow(self, session_id: str) -> dict[str, Any]:
        """Resume a workflow from saved session.
        
        Args:
            session_id: Session ID to resume
            
        Returns:
            Workflow execution result
        """
        try:
            from .persistence import load_state, load_workflow

            # Load saved state
            state = load_state(session_id)
            
            if state.status == "completed":
                return {
                    "status": "completed",
                    "message": "Workflow already completed",
                    "session_id": session_id
                }

            # Load workflow
            workflow = load_workflow(session_id)

            # Resume execution
            result = await self.engine.run(workflow, session_id=session_id)

            # Format result
            return {
                "status": result.status,
                "workflow_id": result.workflow_id,
                "total_time": result.total_time,
                "nodes_executed": len(result.node_results),
                "execution_path": result.execution_path,
                "final_context": result.final_context,
                "session_id": session_id,
                "error": result.error
            }

        except FileNotFoundError as e:
            return {
                "error": f"Session not found: {session_id}",
                "status": "failed"
            }
        except Exception as e:
            self.logger.exception(f"Resume failed: {e}")
            return {
                "error": str(e),
                "status": "failed"
            }

    async def _get_status(self, session_id: str) -> dict[str, Any]:
        """Get status of a workflow session.
        
        Args:
            session_id: Session ID to check
            
        Returns:
            Session status information
        """
        try:
            from .persistence import load_state

            state = load_state(session_id)

            return {
                "session_id": session_id,
                "workflow_id": state.workflow_id,
                "status": state.status,
                "current_node": state.current_node,
                "nodes_completed": len(state.results),
                "execution_path": state.execution_path,
                "context": state.context,
                "node_results": [
                    {
                        "node_id": nr.node_id,
                        "status": nr.status,
                        "execution_time": nr.execution_time,
                        "error": nr.error
                    }
                    for nr in state.results
                ]
            }

        except FileNotFoundError:
            return {
                "error": f"Session not found: {session_id}",
                "status": "failed"
            }
        except Exception as e:
            self.logger.exception(f"Status check failed: {e}")
            return {
                "error": str(e),
                "status": "failed"
            }

    async def _list_sessions(self, show_completed: bool = False) -> dict[str, Any]:
        """List all workflow sessions.
        
        Args:
            show_completed: Whether to include completed sessions
            
        Returns:
            List of session information
        """
        try:
            from .persistence import list_sessions

            sessions = list_sessions()

            # Filter out completed if requested
            if not show_completed:
                sessions = [s for s in sessions if s.status != "completed"]

            return {
                "status": "success",
                "count": len(sessions),
                "sessions": [
                    {
                        "session_id": s.session_id,
                        "workflow_name": s.workflow_name,
                        "status": s.status,
                        "started_at": s.started_at,
                        "updated_at": s.updated_at,
                        "nodes_completed": s.nodes_completed,
                        "nodes_total": s.nodes_total
                    }
                    for s in sessions
                ]
            }

        except Exception as e:
            self.logger.exception(f"List sessions failed: {e}")
            return {
                "error": str(e),
                "status": "failed"
            }


def mount(coordinator, config: dict[str, Any] | None = None) -> WorkflowTool:
    """Mount the workflow tool module.
    
    This is the entry point called by Amplifier to initialize the module.
    
    Args:
        coordinator: Amplifier coordinator for agent spawning
        config: Optional configuration dictionary
        
    Returns:
        Configured WorkflowTool instance
    """
    logger.info("Mounting workflow tool module")
    return WorkflowTool(coordinator, config)


__all__ = ["WorkflowTool", "mount", "Workflow", "WorkflowEngine"]
