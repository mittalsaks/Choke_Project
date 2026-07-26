import axios from "axios";

const api = axios.create({
  baseURL: "http://localhost:8000",
  timeout: 15000,
});

export const getModel = () => api.get("/api/model").then((r) => r.data);

export const simulate = (initial_choke, target_Q, hours) =>
  api
    .post("/api/simulate", { initial_choke, target_Q, hours })
    .then((r) => r.data);

export const runScenario = (key) =>
  api.get(`/api/scenario/${key}`).then((r) => r.data);

export const getHealth = () => api.get("/api/health").then((r) => r.data);

export default api;
