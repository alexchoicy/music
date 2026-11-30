import type * as API from "@music/api";

import { $APIFetch } from "../APIFetchClient";

type CreateDropboxItemRequest = API.CreateDropboxItemRequest;
type CreateDropboxItemResult = API.CreateDropboxItemResult;

export async function createDropboxItems(request: CreateDropboxItemRequest[]) {
	const result = await $APIFetch<CreateDropboxItemResult[]>("/dropbox", {
		method: "POST",
		body: JSON.stringify(request),
	});

	if (result.ok) return result.data;

	if (Array.isArray(result.error.cause))
		return result.error.cause as CreateDropboxItemResult[];

	throw result.error;
}
