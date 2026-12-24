import type { ModelBlock } from "@/lib/api";

import styles from "./conformance.module.css";

/** One line for each block: its kind as a word, or its activity as text. */
function Line({ block }: { block: ModelBlock }) {
  if ("activity" in block) return <li>{block.activity}</li>;
  if ("sequence" in block) return <Group kind="in sequence" blocks={block.sequence} ordered />;
  if ("choice" in block) return <Group kind="one of" blocks={block.choice} />;
  if ("parallel" in block) return <Group kind="in parallel" blocks={block.parallel} />;
  if ("repeat" in block) return <Group kind="one or more times" blocks={[block.repeat]} />;
  return <Group kind="optional" blocks={[block.optional]} />;
}

function Group({ kind, blocks, ordered = false }: { kind: string; blocks: ModelBlock[]; ordered?: boolean }) {
  const List = ordered ? "ol" : "ul";
  return (
    <li>
      <span className={styles.kind}>{kind}</span>
      <List>
        {blocks.map((block, index) => (
          <Line key={index} block={block} />
        ))}
      </List>
    </li>
  );
}

/** The model as nested lists with words. It is not a diagram. */
export function Outline({ model }: { model: ModelBlock }) {
  return (
    <ul className={styles.outline} aria-label="Outline of the model">
      <Line block={model} />
    </ul>
  );
}
