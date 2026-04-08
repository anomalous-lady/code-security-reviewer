import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from tasks import TASKS, grade_action

app = FastAPI(
    title="CodeSecure OpenEnv",
    description="An OpenEnv environment where AI agents review code for security vulnerabilities.",
    version="1.0.0",
)

# In-memory session store
sessions: dict = {}


# ---------- Pydantic Models ----------

class ResetRequest(BaseModel):
    task: Optional[str] = "sql-injection"


class StepAction(BaseModel):
    session_id: str
    action: str  # The agent's full analysis text


class State(BaseModel):
    session_id: str
    task: str
    difficulty: str
    code_snippet: str
    instructions: str
    step: int
    max_steps: int
    done: bool
    last_reward: Optional[float] = None
    last_feedback: Optional[str] = None
    last_action_error: Optional[str] = None


# ---------- Endpoints ----------

@app.get("/health")
def health():
    """Health check — must return 200."""
    return {"status": "ok"}


@app.post("/reset")
def reset(req: ResetRequest = ResetRequest()) -> State:
    """Initialize a new episode. Returns the starting state."""
    task_name = req.task or "sql-injection"

    if task_name not in TASKS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown task '{task_name}'. Valid tasks: {list(TASKS.keys())}",
        )

    task = TASKS[task_name]
    session_id = str(uuid.uuid4())

    state = {
        "session_id": session_id,
        "task": task_name,
        "difficulty": task.get("difficulty", "unknown"),
        "code_snippet": task["snippet"],
        "instructions": task["description"],
        "step": 0,
        "max_steps": 3,
        "done": False,
        "last_reward": None,
        "last_feedback": None,
        "last_action_error": None,
    }

    sessions[session_id] = state
    return State(**state)


@app.post("/step")
def step(action: StepAction):
    """
    Agent submits its vulnerability analysis.
    Returns updated state, reward, done flag, and feedback.
    """
    session = sessions.get(action.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Call /reset first.")

    if session["done"]:
        return {
            "state": State(**session),
            "reward": 0.0,
            "done": True,
            "error": "Episode already finished.",
        }

    error = None
    reward = 0.0
    feedback = ""

    try:
        if not action.action or not action.action.strip():
            raise ValueError("Empty action received.")
        reward, feedback = grade_action(session["task"], action.action)
    except Exception as e:
        error = str(e)
        reward = 0.0
        feedback = "Error during grading."

    session["step"] += 1
    session["last_reward"] = reward
    session["last_feedback"] = feedback
    session["last_action_error"] = error

    # Episode ends when reward is high or max steps reached
    session["done"] = reward >= 0.8 or session["step"] >= session["max_steps"]

    return {
        "state": State(**session),
        "reward": reward,
        "done": session["done"],
        "error": error,
        "feedback": feedback,
    }


@app.get("/state")
def state(session_id: str) -> State:
    """Return the current state of an ongoing session."""
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    return State(**session)


@app.get("/tasks")
def list_tasks():
    """List all available tasks."""
    return [
        {
            "id": name,
            "difficulty": t.get("difficulty"),
            "description": t["description"],
        }
        for name, t in TASKS.items()
    ]
