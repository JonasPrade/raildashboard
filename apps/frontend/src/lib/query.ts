import { MutationCache, QueryClient } from "@tanstack/react-query";

import { invalidateProjectData } from "./invalidateProjectData";

export const queryClient: QueryClient = new QueryClient({
    mutationCache: new MutationCache({
        // After every successful write, see invalidateProjectData.
        onSuccess: () => invalidateProjectData(queryClient),
    }),
    defaultOptions: {
        queries: {
            staleTime: 5 * 60 * 1000,
            refetchOnWindowFocus: false,
            retry: 1,
        },
    },
});
