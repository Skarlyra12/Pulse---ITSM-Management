import Link from "next/link";
import { Fragment } from "react";

import type { Part } from "@/lib/organization";

/**
 * A sentence of the library file with its figures as links. It is one element, so that a grid
 * container lays it out as one item and not as one row for each run of text and each link.
 */
export function Parts({ parts }: { parts: Part[] }) {
  return (
    <span>
      {parts.map((part, index) => (
        <Fragment key={index}>
          {typeof part === "string" ? (
            part
          ) : part.href.startsWith("#") ? (
            <a href={part.href}>{part.text}</a>
          ) : (
            <Link href={part.href}>{part.text}</Link>
          )}
        </Fragment>
      ))}
    </span>
  );
}
