export const text = { type: "string" };

export const object = (properties) => ({
  type: "object",
  properties,
  required: Object.keys(properties),
  additionalProperties: false,
});

export const list = (items) => ({ type: "array", items });

export const oneOf = (values) => ({ type: "string", enum: values });
