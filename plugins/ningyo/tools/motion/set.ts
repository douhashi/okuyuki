// The motion set and the character information that points to it: their shapes and how to read them. Used by the production checks.
// The source of truth for the format is docs/motion.md#motion-set.

/** An id and the name to show on the screen. The order is the order of the choices. */
export interface Entry {
  id: string;
  name: string;
}
/** One motion that the set points to, and the expression to add to it. */
export interface Motion {
  id: string;
  /** The name of a VRM expression. For no expression, leave it empty and set the strength to 0. */
  expression: string;
  /** An integer from 0 to 100. */
  exprWeight: number;
  /** off stops blinking while the motion plays. */
  blink: "auto" | "off";
}
/** characters/<id>/motions.json. The keys of motions are the names of the roles. */
export interface MotionSet {
  idle?: Motion;
  motions: Record<string, Motion>;
}
/** One entry of characters/characters.json. The first of variants is the default. */
export interface CharacterEntry extends Entry {
  /** The multiplier for the length of speech. The larger it is above 1, the slower the speech. */
  lengthScale: number;
  /** model is the name of characters/<model>/, which has the pointer file of the model. */
  variants: (Entry & { model: string })[];
}

export const setOf = (id: string) => `characters/${id}/motions.json`;

/** List the motions of the set, including the idle motion, as [role, motion]. */
export const motionsOf = ({ idle, motions }: MotionSet): [string, Motion][] =>
  Object.entries({ ...(idle !== undefined && { idle }), ...motions });
