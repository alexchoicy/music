import type * as API from "@music/api";
import { queryOptions } from "@tanstack/react-query";

import { $APIFetch } from "../APIFetchClient";

export const dropboxQueries = {
	all: () => ["dropbox"] as const,
	getItems: (status: API.DropboxItemStatus = "Pending") =>
		queryOptions({
			queryKey: [...dropboxQueries.all(), status],
			queryFn: async () => {
				const result = await $APIFetch<API.DropboxItemListItem[]>(
					`/dropbox?status=${status}`,
				);

				if (!result.ok) throw new Error("Failed to load the dropbox");
				return result.data;
			},
		}),
};
