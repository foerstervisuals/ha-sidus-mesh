export const PATTERN_TYPE = "pixels";
export const PIXEL_COUNT = 32;

export const createElement = (tag, className, text) => {
  const element = document.createElement(tag);
  if (tag === "button") element.type = "button";
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};

export const toCssColor = ([hue, saturation]) =>
  `hsl(${hue} 100% ${100 - saturation / 2}%)`;

export const kelvinToCssColor = (kelvin) => {
  const [from, to, share] =
    kelvin < 6000
      ? [[255, 160, 80], [255, 250, 244], (kelvin - 2000) / 4000]
      : [[255, 250, 244], [200, 220, 255], (kelvin - 6000) / 4000];
  const limited = Math.min(1, Math.max(0, share));
  return `rgb(${from.map((value, i) => Math.round(value + (to[i] - value) * limited))})`;
};

export const toLoopingGradient = (colors) => {
  const looped = [...colors, ...colors, colors[0]];
  return `linear-gradient(90deg, ${looped.map(toCssColor).join(", ")})`;
};

export const toDots = (colors) => {
  const stops = [0, 50].flatMap((offset) =>
    colors.flatMap((color, index) => {
      const start = offset + 12 + index * 9;
      const css = toCssColor(color);
      return [
        `transparent ${start}%`,
        `${css} ${start + 1}%`,
        `${css} ${start + 7}%`,
        `transparent ${start + 8}%`,
      ];
    }),
  );
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};

export const toPatternGradient = (pixels) => {
  const stops = pixels.map(([hue, saturation, brightness], index) => {
    const color = `hsl(${hue} 100% ${((100 - saturation / 2) * brightness) / 100}%)`;
    return `${color} ${(index / pixels.length) * 100}% ${((index + 1) / pixels.length) * 100}%`;
  });
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};
