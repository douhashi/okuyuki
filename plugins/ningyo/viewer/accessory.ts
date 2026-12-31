/** The name of an accessory that can be put on and taken off. In the VRM its node is named "Accessory" + name. Any other node has none. */
export const accessoryName = (node: string) =>
  node.match(/^Accessory(.+)$/)?.[1];
