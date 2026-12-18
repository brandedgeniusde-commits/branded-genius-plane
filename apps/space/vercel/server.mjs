// Copyright (c) 2023-present Plane Software, Inc. and contributors
// SPDX-License-Identifier: AGPL-3.0-only
// See the LICENSE file for details.

// Node.js (req, res) handler for apps/space's server build, used as a Vercel function.
import { createRequestListener } from "@react-router/node";
import * as build from "../build/server/index.js";

export default createRequestListener({ build, mode: "production" });
