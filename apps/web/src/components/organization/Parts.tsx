import Link from "next/link";
import { Fragment } from "react";

import type { Part } from "@/lib/organization";

/** A sentence of the library file with its figures as links. */
export function Parts({ parts }: { parts: Part[] }) {
  return (
    <>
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
    </>
  );
}
