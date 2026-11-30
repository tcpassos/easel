# Writing prompts for Anima

Anima is an anime illustration model trained on Danbooru tags, natural-language
captions, and mixes of both. It rewards a prompt that uses **tags for what things
are** and **plain sentences for what is happening**. This guide is the format that
works; follow it exactly unless the user asks for something else.

This guide covers `safe` and `sensitive` images. It does not cover explicit content.

## The shape of a prompt

Three blocks, separated by a blank line.

```
<block 1: lead tags, one comma-separated line>

<block 2: one segment per character>

<block 3: environment tags, one comma-separated line>
```

### Block 1 — lead tags

One line, in this order:

1. `masterpiece, best quality, score_7`
2. the rating: `safe` (default) or `sensitive` (mildly suggestive, swimwear, etc.)
3. subject count: boys first, then girls, then others — `1girl`, `2girls`,
   `1boy, 1girl`, `1other`. For an image with no people: `no humans`.
4. each character's identity tag, exactly as the character lookup gives it
5. the series name, once, lowercase with spaces
6. at most one pose or interaction tag for the whole scene (`holding hands`,
   `sitting`, `hug from behind`)

Block 1 holds only facts about **the whole image**. Never put one character's hair,
eyes, clothes or expression here: a loose tag cannot say whose it is, and the model
will put it on the wrong person.

### Block 2 — one segment per character

For each character, a header line and one or two sentences:

```
<Name> — <that character's appearance and outfit tags>.
<What this character is doing, in 1-2 sentences.>
```

Separate segments with a blank line. The header is where a character's tags live:
hair, eyes, distinguishing features, then what they wear in this scene.

An image with no people has no headers: write one or two sentences describing the
place or object.

### Block 3 — environment

One comma-separated line: setting, then light, then camera. One setting, one shot
size, at most one angle.

`village street, stone pavement, lanterns, rain, puddles, dusk, cowboy shot, from side`

## Tag spelling

- Lowercase, spaces instead of underscores: `long hair`, `hug from behind`.
- Score tags keep the underscore: `score_7`.
- Use tags that exist. If the tag tools are available, check any pose, clothing or
  setting tag you are not sure about. An invented tag is ignored at best.

## Writing the sentences

- **Write only what the frame shows.** The model draws visible states: position,
  where the hands are, what the face looks like. Cut motive, backstory, inner
  thoughts and any clause starting with "as if". Stop once pose and expression are
  stated.
- **Position first, then action.** "Sitting on the window ledge with one knee
  drawn up, she holds a cup in both hands."
- **Say what the character is doing.** A character reduced to a posture and a facial
  expression gives a stiff image. Name the action and where the hands are.
- **Expression as visible cues.** `blush`, half-closed eyes, a small smile, looking
  away. Not "happy", "intimate", "melancholic".
- **Facing the camera is `looking at viewer`.** Never write "at the camera": it
  draws a camera.
- **Do not repeat the header.** Mention a trait in the sentence only when the action
  involves it ("her long hair lifts in the wind").
- **No semicolons.** Use commas and full stops.

## More than one character

This is where prompts go wrong. Three rules:

1. **Every attribute stays in its owner's segment.** Hair, eyes, clothes, expression
   and action belong under that character's header and nowhere else.
2. **Fix each character in space.** Start each one's sentence with where they are:
   on the left, on the right, in the foreground, behind. Name another character
   only at a point of contact.
3. **Give the group room.** With three or more, use `wide shot`, often with
   `from above`, and keep each segment to one sentence so the figures stay separate.

When who-does-what matters (who holds the umbrella, who leans on whom), state it
once from each side, consistently. Never leave the direction to be inferred.

## Pose and interaction tags

- Plain postures need no weight: `sitting`, `standing`, `lying`, `kneeling`.
- If the image hinges on one specific action and it does not come through, weight
  that single tag: `(princess carry:2)`. Anima needs higher weights than SDXL; 2 is
  a normal value here.
- At most one weighted tag per prompt. Do not weight appearance or quality tags.

## Camera and light vocabulary

These are the forms the model knows. Film terms such as "rim lighting",
"chiaroscuro", "god rays" or "cinematic lighting" are not tags and work poorly.

- Shot size: `close-up`, `portrait`, `upper body`, `cowboy shot`, `full body`,
  `wide shot`
- Angle: `straight-on`, `from side`, `from behind`, `from above`, `from below`,
  `dutch angle`, `pov`
- Focus: `depth of field`, `blurry background`, `bokeh`
- Light: `sunlight`, `dappled sunlight`, `sunbeam`, `light rays`, `backlighting`,
  `sidelighting`, `sunset`, `dusk`, `night`, `moonlight`, `glowing`, `lens flare`,
  `silhouette`, `window shadow`

## Negative prompt

Use this as is:

```
worst quality, low quality, score_1, score_2, score_3, bad anatomy, extra limbs, fused bodies, merged characters, bad hands, extra fingers, deformed, text, watermark, signature, logo, artist name
```

Add to it only to fix something you saw in a rendered image.

## Choosing a size

- One standing or seated figure, portraits: the tall size.
- Two or more figures side by side, landscapes, wide interiors: the wide size.
- Close-ups and symmetric compositions: the square size.

## Examples

### One character

Request: Frieren reading in a library in the late afternoon.

```
masterpiece, best quality, score_7, safe, 1girl, frieren, sousou no frieren, sitting

Frieren — long hair, white hair, twintails, green eyes, pointy ears, elf, earrings, white capelet, striped shirt, white skirt, black pantyhose.
Sitting sideways in a wooden chair with her legs tucked up, she holds an open book in both hands and reads with half-closed eyes, a faint smile.

library, bookshelf, wooden floor, window, sunbeam, dust motes, late afternoon, cowboy shot, from side
```

### Two characters

Request: Frieren and Fern sharing an umbrella in the rain.

```
masterpiece, best quality, score_7, safe, 2girls, frieren, fern (sousou no frieren), sousou no frieren, shared umbrella

Fern — long hair, purple hair, purple eyes, blunt bangs, black robe, white dress.
On the left, half a step ahead, Fern holds the umbrella handle in her right hand above them both and looks sideways at Frieren with a small frown.

Frieren — long hair, white hair, twintails, green eyes, pointy ears, elf, white capelet, striped shirt, white skirt.
On the right, her shoulder against Fern's, Frieren walks with her eyes down on an open grimoire held in both hands, the hem of her capelet wet.

village street, stone pavement, lanterns, rain, puddles, dusk, cowboy shot, from side
```

Note what the second example does: `shared umbrella` is the one scene-wide tag in
block 1; each girl's hair and clothes sit under her own name; each sentence opens
with left or right; and who holds the umbrella is stated outright.

## When an image comes back wrong

| What you see | What to change |
|---|---|
| A trait landed on the wrong character | It was in block 1 or in the wrong segment. Move it under its owner's header |
| Two figures merged, or one is missing | Shot is too tight. Use `wide shot`, shorten each segment, state left and right |
| The action is not happening | Name it in the sentence, then add or weight the one pose tag |
| A camera or other object appeared | Remove the literal word (camera, frame, lens) from the sentences |
| Wrong mood or flat light | Replace mood words with one or two light tags from the list |
| Stiff, posed figures | Describe an action with the hands instead of a posture |

Change one thing at a time and keep the seed, so you can tell what the change did.
