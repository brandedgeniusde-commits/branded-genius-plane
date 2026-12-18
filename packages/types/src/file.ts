/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { EFileAssetType } from "./enums";

export type TFileMetaDataLite = {
  name: string;
  // file size in bytes
  size: number;
  type: string;
};

export type TFileEntityInfo = {
  entity_identifier: string;
  entity_type: EFileAssetType;
};

export type TFileMetaData = TFileMetaDataLite & TFileEntityInfo;

export type TFileSignedURLResponse = {
  asset_id: string;
  asset_url: string;
  upload_data: TFileUploadData;
};

/**
 * Upload instructions from the API. A presigned POST (MinIO, S3) has no `method` and
 * carries the policy in `fields`; a presigned PUT (Supabase Storage) has `method: "PUT"`,
 * empty `fields` and the `headers` to send with the file as the request body.
 */
export type TFileUploadData =
  | {
      url: string;
      method?: "POST";
      fields: {
        "Content-Type": string;
        key: string;
        "x-amz-algorithm": string;
        "x-amz-credential": string;
        "x-amz-date": string;
        policy: string;
        "x-amz-signature": string;
      };
    }
  | {
      url: string;
      method: "PUT";
      headers: Record<string, string>;
      fields: Record<string, never>;
    };

/** Request to send to `upload_data.url`, built by `generateFileUploadPayload`. */
export type TFileUploadPayload =
  | { method: "POST"; body: FormData; headers: Record<string, string> }
  | { method: "PUT"; body: File; headers: Record<string, string> };

export type TDuplicateAssetData = {
  entity_id: string;
  entity_type: EFileAssetType;
  project_id?: string;
  asset_ids: string[];
};

export type TDuplicateAssetResponse = Record<string, string>; // asset_id -> new_asset_id
