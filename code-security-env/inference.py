"""
CodeSecure OpenEnv — Inference Script
Follows the mandatory [START] / [STEP] / [END] log format.

Usage:
    python inference.py

Required env vars:
    API_BASE_URL   LLM API endpoint   (default: https://router.huggingface.co/v1)
    MODEL_NAME     Model identifier   (default: Qwen/Qwen2.5-72B-Instruct)
    HF_TOKEN       HuggingFace token  (required)
    TASK_NAME      Task to run        (default: sql-injection)
    BASE_URL       CodeSecure env URL (default: http://localhost:8000)
"""

import os
import sys
from typing import List, Optional

import requests
from openai import OpenAI

# ---------- Configuration ----------
API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
HF_TOKEN = os.getenv("HF_TOKEN") or os.getenv("API_KEY")
TASK_NAME = os.getenv("TASK_NAME", "sql-injection")
ENV_BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

MAX_STEPS = 3
TEMPERATURE = 0.3
MAX_TOKENS = 512
SUCCESS_SCORE_THRESHOLD = 0.5

ENV_NAME = "code-security-reviewer"


# ---------- Logging (mandatory format) ----------

def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(step: int, action: str, reward: float, done: bool, error: Optional[str]) -> None:
    # Truncate action for log line readability; no newlines allowed
    safe_action = action.replace("\n", " ").replace("\r", "")[:120]
    error_val = error if error else "null"
    done_val = str(done).lower()
    print(
        f"[STEP] step={step} action={safe_action!r} reward={reward:.2f} done={done_val} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, score: float, rewards: List[float]) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    success_val = str(success).lower()
    print(
        f"[END] success={success_val} steps={steps} score={score:.2f} rewards={rewards_str}",
        flush=True,
    )


# ---------- Environment helpers ----------

def env_reset(task: str) -> dict:
    resp = requests.post(f"{ENV_BASE_URL}/reset", json={"task": task}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def env_step(session_id: str, action: str) -> dict:
    resp = requests.post(
        f"{ENV_BASE_URL}/step",
        json={"session_id": session_id, "action": action},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ---------- Agent ----------

def build_prompt(instructions: str, code_snippet: str) -> str:
    return (
        f"{instructions}\n\n"
        f"```python\n{code_snippet}\n```\n\n"
        "Provide a thorough security analysis. Identify each vulnerability by name, "
        "explain where it occurs in the code, describe the risk, and suggest a fix."
    )


def call_llm(client: OpenAI, prompt: str) -> str:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert application security engineer. "
                    "You carefully analyze code for security vulnerabilities and provide "
                    "detailed, accurate assessments."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    return response.choices[0].message.content.strip()


# ---------- Main ----------

def run_episode(client: OpenAI, task: str) -> dict:
    """Run a single episode for the given task."""
    log_start(task=task, env=ENV_NAME, model=MODEL_NAME)

    rewards: List[float] = []
    steps = 0
    done = False
    success = False
    error = None

    try:
        # Reset environment
        state = env_reset(task)
        session_id = state["session_id"]
        instructions = state["instructions"]
        code_snippet = state["code_snippet"]

        prompt = build_prompt(instructions, code_snippet)

        for step_num in range(1, MAX_STEPS + 1):
            if done:
                break

            # Get agent action
            action_text = call_llm(client, prompt)

            # Step environment
            result = env_step(session_id, action_text)
            reward = result.get("reward", 0.0)
            done = result.get("done", False)
            error = result.get("error", None)

            rewards.append(reward)
            steps = step_num

            log_step(step=step_num, action=action_text, reward=reward, done=done, error=error)

            if done:
                break

        score = rewards[-1] if rewards else 0.0
        success = score >= SUCCESS_SCORE_THRESHOLD

    except Exception as e:
        error = str(e)
        score = rewards[-1] if rewards else 0.0
        success = False
        print(f"Episode error: {e}", file=sys.stderr, flush=True)

    log_end(success=success, steps=steps, score=score, rewards=rewards)

    return {"task": task, "score": score, "success": success, "steps": steps}


def main():
    if not HF_TOKEN:
        print("ERROR: HF_TOKEN environment variable not set.", file=sys.stderr)
        sys.exit(1)

    client = OpenAI(api_key=HF_TOKEN, base_url=API_BASE_URL)

    tasks = [TASK_NAME] if TASK_NAME != "all" else ["sql-injection", "hardcoded-secrets", "multi-vuln"]

    results = []
    for task in tasks:
        result = run_episode(client, task)
        results.append(result)

    # Summary
    print("\n--- Summary ---", flush=True)
    for r in results:
        status = "PASS" if r["success"] else "FAIL"
        print(f"  [{status}] {r['task']} | score={r['score']:.2f} | steps={r['steps']}", flush=True)


if __name__ == "__main__":
    main()
