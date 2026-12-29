# Outfits, Changing Clothes, And Download Size

For a second outfit, a coat that comes off, or a file that has become too large. The sizes and counts were measured on one avatar with two outfits.

## Agree First
- The style, shown as a gray model on the body before any color, like the clothes of the first outfit.
- What belongs to the coat. The user counts what hangs on it or is worn over it (a tape, a strap, a cushion on the sleeve) as part of the coat, so it goes when the coat goes.
- The performance rank. [Objects that are switched off count too](https://creators.vrchat.com/avatars/avatar-performance-ranking-system), so each outfit adds its full triangles, meshes, and materials: with a second one, Good is hard to keep. Say this with numbers, and let the user choose between quality and rank.

## Divide By What Is Visible Together
- One mesh for the face, one for body and hair, and for each outfit one for the base and one for the coat. An object is then switched as a whole.
- An inner layer that two outfits share stays one mesh, with a material or a shape key for each outfit.
- Under a tight sleeve, make the arm thinner with a shape key that is on while the sleeve is worn, instead of cutting it away. A cut arm shows when the coat comes off.
- Taking the coat off shows what nobody has seen before. Look at the outfit without it from all sides, at rest and in the test poses: shadow of the coat baked into the shirt, cloth that was reduced because it was hidden, scraps, an open back of a collar. Bake it again without the coat.

## Cloth
- Make a new garment as flat pieces placed around the body and dropped on it by a cloth simulation, then freeze the result. It hangs like cloth, which a shell pushed outwards from the body does not.
- Test the coat of one outfit with the trousers of that outfit in walk, run, crouch, and on a chair. Trousers push through at the side and the hem of the coat first; move the part of them that the coat hides inwards.

## Menu
- Keep the outfits in one table in the build script: name, meshes, coat, PhysBones, icon. Meshes, menu, parameters, and animations are built from it, so that the next outfit is one row.
- An Int parameter for the outfit and a Bool for the coat, [saved and synchronized](https://creators.vrchat.com/avatars/animator-parameters). An Int takes 8 of the 256 synchronized bits, a Bool 1. One page of a menu holds [8 controls](https://creators.vrchat.com/avatars/expression-menu-and-controls/).
- Animate every switched object in every state, also the ones that are off, so that no state keeps something from the one before.
- Switch the PhysBones of an outfit together with it, and set «Reset When Disabled». Otherwise a strap comes back where it hung when it was switched off.
- Test each change from each state to each other one, n × (n−1) of them: compare which objects and shape keys are on with the table. Then run `Walk` and `View` for each state with `-on` and `-off`.

## Download Size
- [The limit on PC](https://creators.vrchat.com/avatars/avatar-size-limits) was 200 MB to download and 500 MB unpacked on 2026-12-29. Friends load the avatar long before that is a problem, so ask what is large first: list the size of every texture in the built bundle.
- Change the format before the resolution. The bundle is compressed again, and BC7 hardly shrinks in it: a texture of 2048 pixels took 2 to 3 MB as BC7 and 0.6 to 1.2 MB as DXT1. BC7 stays for smooth skin and eyes, where DXT1 shows blocks; cloth takes DXT1.
- Then halve textures of parts that are small in the picture. Do not reduce masks for painted shadow much: their borders become steps.
- Compare the avatar before and after, close to the face and at two meters. One avatar went from 33.5 to 15.5 MB this way.
