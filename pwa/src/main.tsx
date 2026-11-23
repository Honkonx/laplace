import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import { App } from "./App";
import { registrarServiceWorker } from "@/lib/registrarServiceWorker";
import { iniciarApariencia } from "@/lib/tema";

iniciarApariencia();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

registrarServiceWorker();
