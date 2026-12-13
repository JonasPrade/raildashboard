import type { ReactNode } from "react";
import { Anchor, Group, Text } from "@mantine/core";
import { ExternalLink } from "lucide-react";

/** Host of a URL without a leading "www.", or null when it does not parse. */
function linkHost(url: string): string | null {
    try {
        return new URL(url).hostname.replace(/^www\./, "") || null;
    } catch {
        return null;
    }
}

/**
 * An external link as a quiet source line ("Quelle: host ↗") below a text,
 * instead of the raw URL or a framed button: long URLs have no break points
 * and overflow narrow cards (360 px), a button competes with the text. The
 * link text is the given label, else the host; the full URL stays in the
 * tooltip. Long labels are cut with an ellipsis, never overflow.
 */
export function SourceLink({ url, label }: { url: string; label?: ReactNode }) {
    const host = linkHost(url);
    const text = label ?? host ?? "Link öffnen";
    return (
        <Group gap={4} wrap="nowrap" maw="100%" style={{ minWidth: 0 }}>
            <Text size="xs" c="dimmed" style={{ flexShrink: 0 }}>
                Quelle:
            </Text>
            <Anchor
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                size="xs"
                fw={600}
                title={url}
                style={{ display: "inline-flex", alignItems: "center", gap: 3, minWidth: 0 }}
            >
                <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {text}
                </span>
                <ExternalLink size={12} aria-hidden style={{ flexShrink: 0 }} />
            </Anchor>
        </Group>
    );
}
