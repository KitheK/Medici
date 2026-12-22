// Boot Option C workspace and route overlays with the hash.

import { createApi } from "./api.js";
import { createWorkspace } from "./workspace.js";

const api = createApi();
const root = document.getElementById("app");
createWorkspace(root, { api });