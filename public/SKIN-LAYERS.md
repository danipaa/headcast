# Headcast skin: the layer stack

Skin is kept as 14 separate maps. The website mixes them on the graphics card (`src/skin/maps.js`), Blender mixes them live (`skin_layers.build_material`), and NumPy can bake them (`skin_layers.compose`). All three use the same order.

## 1. The layers

"Unit" is what the picture means: value = (pixel - zero) x unit.

| # | Map | Colour space | How it blends | Strength | What drives the mask |
|---|---|---|---|---|---|
| 01 | base_tone | sRGB | The start: one colour from two-layer light transport (melanin over blood) | tone 0 to 3.3 | none |
| 02 | vascular_warmth | Non-Color, zero .25, unit 3 | Multiply by exp(amount x blood response) | 0 to 2, default 1 | Cheeks, nose tip and wings, ears, chin, lids, lips, tiny vessels |
| 03 | cool_undertone | Non-Color, 0 to 1 | Multiply by exp(-amount x (.20, .055, .04)) | 0 to 1.5, default .35 | Jaw, temples, neck, under the lower lip and eyes |
| 04 | melanin_variation | Non-Color, zero .25, unit 2 | Multiply by exp(amount x melanin response) | 0 to 2, default 1 | Freckles, moles, sun marks, blotches, photo detail |
| 05 | wrinkle_height | Non-Color, zero .5, unit 1.2 mm | Add in millimetres | 0 to 2.5 | Forehead, frown, crow's feet, nose to mouth, neck; grows with age |
| 06 | pore_height | Non-Color, zero .5, unit .4 mm | Add, times (1 - scar) | 0 to 2.5 | Dense on nose and inner cheek, less on forehead and chin, none on lids and lips |
| 07 | grain_height | Non-Color, zero .5, unit .4 mm | Add, times (1 - scar) | 0 to 2.5 | Skin cells everywhere, lip lines, flakes |
| 08 | base_roughness | Non-Color | The start: about .55 | -.3 to +.3 | Slightly smoother T-zone, rougher neck |
| 09 | oil_mask | Non-Color | Subtract from roughness; add to Coat | 0 to 1, default .45 | Forehead, nose, chin, lids |
| 10 | dryness_mask | Non-Color | Add .26 to roughness; lifts flakes | 0 to 1, default .15 | Where oil is low, in folds, beside the nose |
| 11 | scatter_weight | Non-Color | Multiply into Subsurface Weight | 0 to 1, default .5 | High on ears, nostrils, lids, lips; low over bone |
| 12 | lip_mask | Non-Color | Fades every lip property | none | Distance from the lip border |
| 13 | scar_mask | Non-Color. R: scar, G: height + .5 mm, B: freshness | Changes all channels at once | 0 to 1 | Up to eight placed scars |
| 14 | cavity | Non-Color | Multiply into colour (30%), shine and scatter | 0 to 1, default .6 | Measured from the summed height |

## 2. Order of work

1. **Colour.** tone, melanin marks, blood, cool tones, scar colour, cavity. Pigments absorb light, so they multiply. Mixing toward a flat red or brown gives make-up, not skin.
2. **Relief.** wrinkles + pores + grain + scars, all in millimetres, then one normal at the end. If you only have normal maps, use `reoriented()` (Reoriented Normal Mapping). Overlay flattens pores that sit on a fold.
3. **Roughness.** base, minus oil, plus dryness, plus a little in cavities, times .8 on scars. Kept between .22 and .90.
4. **Two highlights.** The skin itself: Roughness and Specular. The oily film: Coat, tighter and weaker, with a calmer normal because oil fills the finest grain. Dry patches lose the film first.
5. **Scatter.** Random Walk (Skin), radius 1 / .32 / .16, scale 3 mm, times the scatter map and a little cavity.

**Lips.** Everything follows the distance from the border, wobbled by noise. The colour crosses about 4 mm on the upper lip and 6 mm on the lower lip and at the corners. Lip lines use a wider mask, so they run on into the skin. Pores fade out as the lip fades in. Lips get more scatter, lower roughness and a wetter film.

**Scars.** One mask, four changes. Colour: pale when healed, red when fresh. Height: sunken with a soft raised rim, or raised. Pores and grain: removed (94%). Surface: smoother by up to 20%, with a little more scatter while fresh. The edge fades over about half the scar's width and wobbles.

## 3. Rules that prevent the usual faults

| Fault | Cause | Rule |
|---|---|---|
| Plastic shine | One even highlight, or roughness under .3 all over | Break roughness up by 5 to 10%, keep two highlights, and turn relief smaller than a pixel into roughness |
| Black pores | Pores painted dark in the colour map as well as shaded | Colour loses 30% of the cavity at most. Let the shine do the rest |
| Waxy skin | Scatter too wide or too strong | Scale 2 to 4 mm, weight under .5 except ears, nostrils, lids and lips. Never blur the normal map |
| Grey, dead skin | Cool layer too strong, or shadows baked in | Cool under .6. Take the light out of a photo before using it |
| Noisy relief | All detail at one size | Three sizes: folds 1 to 3 mm wide, pores .2 to .4 mm, grain about .5 mm cells but only .05 mm deep |
| Visible lip line | A mask made from mesh faces | Use distance in millimetres plus noise |

## 4. Use it in Blender

```python
import sys; sys.path.append(r"C:/folder/with/the/maps")
import skin_layers, bpy
bpy.context.object.active_material = skin_layers.build_material(r"C:/folder/with/the/maps")
```

The material is one node called Headcast Skin with a slider for each layer.
