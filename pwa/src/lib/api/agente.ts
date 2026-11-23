import { AGENT_URL, requestAt } from "./cliente";

// ---- Agente Laplace ----

export interface AgentMemory { scope: string; kind: string; topic_key: string; content: string; confidence: number; source: string; }
export interface AgentTask { id: string; kind: string; status: string; cancel_requested?: boolean; created_at: string; output: Record<string, unknown>; error: string | null; }
export interface AgentRun { id: string; agent: string; status: string; created_at: string; output: Record<string, string | null>; }
export interface AgentTool { name: string; description: string; risk: string; requires_admin: boolean; requires_confirmation: boolean; }
export interface AgentEvent { id: number; type: string; task_id: string | null; created_at: string; }
export interface AgentKnowledge { namespace: string; topic_key: string; content: string; source: string; }
export interface AgentSubagent { id: string; name: string; kind: string; capabilities: string[]; enabled: boolean; }
export interface AgentProposal { id: string; scope: string; topic_key: string; status: string; }

export async function conversarConAgente(message: string, sessionId: string | null, usarIa: boolean) {
  return requestAt<{ session_id: string; run_id: string; respuesta: string; modo: string; herramienta: string | null }>(AGENT_URL, "/api/v1/agent/chat", {
    method: "POST",
    body: JSON.stringify({ message, session_id: sessionId, channel: "pwa", usar_ia: usarIa }),
  });
}

export async function listarMemoriaAgente() {
  return requestAt<{ memory: AgentMemory[] }>(AGENT_URL, "/api/v1/agent/memory");
}

export async function listarTareasAgente() {
  return requestAt<{ tasks: AgentTask[] }>(AGENT_URL, "/api/v1/agent/tasks");
}

export async function listarRunsAgente() {
  return requestAt<{ runs: AgentRun[] }>(AGENT_URL, "/api/v1/agent/runs");
}

export async function listarHerramientasAgente() {
  return requestAt<{ tools: AgentTool[] }>(AGENT_URL, "/api/v1/agent/tools");
}

export async function listarEventosAgente() {
  return requestAt<{ events: AgentEvent[] }>(AGENT_URL, "/api/v1/agent/events");
}

export async function listarConocimientoAgente() {
  return requestAt<{ knowledge: AgentKnowledge[] }>(AGENT_URL, "/api/v1/agent/knowledge");
}

export async function listarSubagentesAgente() {
  return requestAt<{ subagents: AgentSubagent[] }>(AGENT_URL, "/api/v1/agent/subagents");
}

export async function listarPropuestasAgente() {
  return requestAt<{ proposals: AgentProposal[] }>(AGENT_URL, "/api/v1/agent/learning/proposals");
}
