#!/usr/bin/env python3
"""Generate PS2-style AI sitcom episode workspaces, prompts, and dialogue specs."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CAST = {
    "DANTE": {
        "role": 'The "Mm." man — starts every line with a slow "Mm." and calmly agrees with every bad idea like it is wisdom',
        "desc": "Adult man, mid 30s, lean build, olive skin, slicked dark hair with grey streaks, neat stubble, dark eyes",
        "outfit": "black turtleneck, charcoal trousers, black dress shoes, small round silver glasses",
        "recap": "black turtleneck, charcoal trousers, slicked dark hair with grey streaks, small round silver glasses",
        "expression": "deadpan calm expression",
        "voice": "deep, slow, flat, deadpan American English",
        "personality": "Deadpan, unbothered, speaks slowly as if every terrible decision is profound wisdom",
    },
    "ROCCO": {
        "role": "The bro — loud, excited, says or buys something absurd, and Dante always backs him",
        "desc": "Adult man, early 30s, stocky build, fair skin, curly red hair, red goatee, bright eyes",
        "outfit": "green tracksuit with white stripes, white tank top underneath, white sneakers, thin gold chain",
        "recap": "green tracksuit with white stripes, white tank top, thin gold chain, curly red hair, red goatee",
        "expression": "wide excited grin",
        "voice": "loud, hyped, emotional American English",
        "personality": "Over-enthusiastic bro who treats every bad purchase or stunt like a miracle",
    },
    "LUCIA": {
        "role": "The woman with logic — points out the obvious problem and cannot believe what she is hearing",
        "desc": "Adult woman, early 30s, athletic build, warm tan skin, high black ponytail, dark eyebrows, brown eyes",
        "outfit": "oversized cream blazer, black top, cream trousers, simple flats, gold hoop earrings",
        "recap": "oversized cream blazer, black top, cream trousers, gold hoops, high black ponytail",
        "expression": "disbelieving raised-eyebrow stare",
        "voice": "sharp, fast, exasperated American English",
        "personality": "Grounded, logical, visibly losing patience in real time",
    },
}

# Pre-authored 2-clip episode specs for all 25 ideas from ps2-sitcom-prompt-library.md
IDEAS: list[dict] = [
    {
        "id": 1,
        "slug": "01-gaming-chair",
        "title": "The Gaming Chair",
        "location": "small cramped living room in a city apartment at night, harsh overhead lamp light",
        "props": "an empty wooden dining table, a stack of unpaid rent envelopes on a counter, and a massive neon-trimmed ergonomic gaming chair sitting dead center where the couch should be",
        "ambient": ["overhead fluorescent hum", "distant street traffic", "leather chair creak"],
        "bg_motion": "dust motes drifting slowly under the ceiling lamp",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "points furiously at the giant chair", "You spent the rent on a gaming chair?!"),
            ("3-5s", "Close-up", "DANTE", "sits calmly in the chair, hands folded", "Mm. Lumbar support."),
            ("5-9s", "Two-shot", "LUCIA", "waves a rent envelope in the air", "We're getting evicted Friday!"),
            ("9-12s", "Close-up", "DANTE", "leans back slightly with zero emotion", "Mm. Reclines one-eighty."),
            ("12-15s", "Medium", "LUCIA", "stares blankly as Dante spins slowly", "It has wheels!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in holding an energy drink and gasps", "Bro. Is that the Titan Pro?"),
            ("3-6s", "Close-up", "DANTE", "nods slowly from the chair", "Mm. Memory foam."),
            ("6-10s", "Two-shot", "ROCCO", "tears up, clasping his hands together", "Your spine is finally safe."),
            ("10-15s", "Wide", "DANTE", "pats the armrest; Rocco kneels to touch it while Lucia buries her face in her hands", "Mm. Sit on the floor."),
        ],
    },
    {
        "id": 2,
        "slug": "02-second-dog",
        "title": "The Second Dog",
        "location": "narrow apartment hallway and kitchenette at afternoon, warm window light",
        "props": "two oversized dog bowls, a chewed sneaker on the rug, and a giant fluffy sheepdog sitting next to a smaller terrier",
        "ambient": ["soft dog panting", "collar tags jingling", "muffled hallway footsteps"],
        "bg_motion": "both dogs wagging their tails slowly in the background",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "points at the huge second dog", "You adopted a second dog?!"),
            ("3-5s", "Close-up", "DANTE", "looks down calmly", "Mm. The first one was lonely."),
            ("5-9s", "Two-shot", "LUCIA", "holds up a chewed sneaker", "We live on the fourth floor!"),
            ("9-12s", "Close-up", "DANTE", "nods with flat certainty", "Mm. Good cardio."),
            ("12-15s", "Medium", "LUCIA", "stares at him in disbelief", "He's bigger than the sofa!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "opens the door holding a giant squeaky bone", "Bro. You got a wolf?!"),
            ("3-6s", "Close-up", "DANTE", "places a hand gently near the dog", "Mm. Emotional support."),
            ("6-10s", "Two-shot", "ROCCO", "wipes away a tear, beaming", "They look like brothers."),
            ("10-15s", "Wide", "DANTE", "puts an arm around Rocco while Lucia holds her temples", "Mm. Now get a third."),
        ],
    },
    {
        "id": 3,
        "slug": "03-arizona-boat",
        "title": "The Boat in Arizona",
        "location": "sun-baked suburban driveway in Phoenix Arizona at noon, harsh desert sunlight and clear blue sky",
        "props": "dry gravel yard, a cactus by the mailbox, and a twenty-foot white fiberglass speedboat on a trailer blocking the garage",
        "ambient": ["dry desert wind", "cicadas buzzing", "distant highway hum"],
        "bg_motion": "heat haze shimmering above the driveway asphalt",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "gestures wildly at the speedboat in the driveway", "You bought a boat in Arizona?!"),
            ("3-5s", "Close-up", "DANTE", "stands beside the hull, squinting calmly", "Mm. Sea breeze."),
            ("5-9s", "Two-shot", "LUCIA", "points at the desert horizon", "There is no ocean here!"),
            ("9-12s", "Close-up", "DANTE", "taps the fiberglass side", "Mm. Wait for rain."),
            ("12-15s", "Medium", "LUCIA", "stares silently at the cactus, jaw dropped", "It's a hundred degrees!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "runs up wearing flip-flops and sunglasses", "Bro. Did you name her?!"),
            ("3-6s", "Close-up", "DANTE", "looks proudly at the bow", "Mm. The Tax Write-Off."),
            ("6-10s", "Two-shot", "ROCCO", "climbs onto the trailer ladder, hyped", "I'm bringing my fishing rod!"),
            ("10-15s", "Wide", "DANTE", "climbs up beside Rocco while Lucia covers her eyes", "Mm. Captain on deck."),
        ],
    },
    {
        "id": 4,
        "slug": "04-day-trader",
        "title": "Day One Trader",
        "location": "dim bedroom desk setup at morning, blue monitor glow mixed with blinds sunlight",
        "props": "four blank dark monitors lined up on a folding table, an empty coffee mug, and a folded resignation letter",
        "ambient": ["mouse clicks", "computer fan whirring", "distant morning birds"],
        "bg_motion": "ceiling fan spinning lazily overhead",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "holds up his badge and resignation letter", "You quit your job today?!"),
            ("3-5s", "Close-up", "DANTE", "stares solemnly at the dark screens", "Mm. Day trader now."),
            ("5-9s", "Two-shot", "LUCIA", "points at the monitors", "You started ten minutes ago!"),
            ("9-12s", "Close-up", "DANTE", "adjusts his round glasses", "Mm. Down four hundred."),
            ("12-15s", "Medium", "LUCIA", "freezes in horror", "And you're smiling?!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "bursts in holding two iced coffees", "Bro. We're beating Wall Street?!"),
            ("3-6s", "Close-up", "DANTE", "nods with slow gravitas", "Mm. Buy high, sell low."),
            ("6-10s", "Two-shot", "ROCCO", "eyes wide with awe", "That's the secret strategy!"),
            ("10-15s", "Wide", "DANTE", "clinks coffee cups with Rocco while Lucia walks out slowly", "Mm. Financial freedom."),
        ],
    },
    {
        "id": 5,
        "slug": "05-400-haircut",
        "title": "The $400 Haircut",
        "location": "bright minimalist apartment bathroom at evening, warm mirror bulbs",
        "props": "a tiny salon receipt on the sink counter, hair clippers, and a magnifying hand mirror",
        "ambient": ["bathroom exhaust fan hum", "sink faucet drip", "muffled street noise"],
        "bg_motion": "steam curling faintly near the mirror",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "holds the receipt inches from Dante's face", "Four hundred dollars for a haircut?!"),
            ("3-5s", "Close-up", "DANTE", "touches his identical hair gently", "Mm. Precision trim."),
            ("5-9s", "Two-shot", "LUCIA", "leans closer, squinting at his head", "It looks the exact same!"),
            ("9-12s", "Close-up", "DANTE", "gazes into the mirror", "Mm. That's the skill."),
            ("12-15s", "Medium", "LUCIA", "drops her hands to her sides", "He cut three hairs!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "steps into the doorway and gasps dramatically", "Bro. Look at that fade."),
            ("3-6s", "Close-up", "DANTE", "turns his head two millimeters", "Mm. Master barber."),
            ("6-10s", "Two-shot", "ROCCO", "squints with deep emotion", "You look ten years younger."),
            ("10-15s", "Wide", "DANTE", "nods at Rocco while Lucia slams the mirror shut", "Mm. Booked next week."),
        ],
    },
    {
        "id": 6,
        "slug": "06-gym-wedding",
        "title": "The Gym Wedding",
        "location": "kitchen dining table covered in wedding seating charts at night, warm pendant light",
        "props": "a white wedding binder, pink place cards, and a giant chalk-dusted protein tub on the table",
        "ambient": ["paper rustling", "refrigerator hum", "distant city siren"],
        "bg_motion": "overhead pendant lamp swaying gently",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "slams the guest list onto the table", "Who are sixty Bench Press Bros?!"),
            ("3-5s", "Close-up", "DANTE", "sips calmly from a shaker bottle", "Mm. The six a.m. crew."),
            ("5-9s", "Two-shot", "LUCIA", "points at the seating chart", "You don't know their last names!"),
            ("9-12s", "Close-up", "DANTE", "nods slowly", "Mm. Just call them Chad."),
            ("12-15s", "Medium", "LUCIA", "stares at the ceiling in despair", "My grandmother has no chair!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in flexing in his green tracksuit", "Bro. Are we doing a group flex?"),
            ("3-6s", "Close-up", "DANTE", "nods once with total seriousness", "Mm. During the vows."),
            ("6-10s", "Two-shot", "ROCCO", "puts a hand over his heart", "I love this family."),
            ("10-15s", "Wide", "DANTE", "fist-bumps Rocco while Lucia closes the binder forever", "Mm. Bring the chalk."),
        ],
    },
    {
        "id": 7,
        "slug": "07-kept-the-box",
        "title": "Kept the Box",
        "location": "tidy living room with hardwood floor at afternoon, soft daylight through curtains",
        "props": "a small store receipt on the coffee table and a massive empty cardboard box sitting proudly on the rug",
        "ambient": ["cardboard creaking", "clock ticking", "distant traffic"],
        "bg_motion": "curtain edge fluttering gently by the window",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "points at the empty cardboard box", "Where is the espresso machine?!"),
            ("3-5s", "Close-up", "DANTE", "pats the top of the empty box", "Mm. Returned it."),
            ("5-9s", "Two-shot", "LUCIA", "stares from Dante to the box", "Then why is the box here?!"),
            ("9-12s", "Close-up", "DANTE", "looks inside with reverence", "Mm. Thick cardboard."),
            ("12-15s", "Medium", "LUCIA", "blinks slowly in silence", "You kept trash!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "steps in and taps the box walls", "Bro. Double-walled corrugated?"),
            ("3-6s", "Close-up", "DANTE", "nods approvingly", "Mm. Good structural integrity."),
            ("6-10s", "Two-shot", "ROCCO", "crawls halfway inside, amazed", "It's bigger than my studio."),
            ("10-15s", "Wide", "DANTE", "closes the flaps over Rocco while Lucia rubs her eyes", "Mm. Rent is twelve hundred."),
        ],
    },
    {
        "id": 8,
        "slug": "08-fantasy-baby",
        "title": "Fantasy Baby Name",
        "location": "pastel nursery room with a wooden crib at afternoon, soft sunlight",
        "props": "a crib with yellow blankets, stuffed football plushie, and an official birth certificate form on a dresser",
        "ambient": ["soft mobile chime", "ceiling fan hum", "distant lawnmower"],
        "bg_motion": "crib mobile turning slowly above the crib",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "holds the birth certificate form up", "You named our son Touchdown?!"),
            ("3-5s", "Close-up", "DANTE", "tucks the football plushie in", "Mm. Middle name Blitz."),
            ("5-9s", "Two-shot", "LUCIA", "stares at him in sheer shock", "He's going to apply for jobs!"),
            ("9-12s", "Close-up", "DANTE", "folds his arms calmly", "Mm. Instant hire."),
            ("12-15s", "Medium", "LUCIA", "slumps against the dresser", "We agreed on Oliver!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "tiptoes in wearing a foam finger", "Bro. Did he win the championship?"),
            ("3-6s", "Close-up", "DANTE", "nods toward the crib", "Mm. Undefeated season."),
            ("6-10s", "Two-shot", "ROCCO", "salutes the crib emotionally", "Future first-round pick."),
            ("10-15s", "Wide", "DANTE", "salutes back while Lucia hides her face in a blanket", "Mm. Draft day starts now."),
        ],
    },
    {
        "id": 9,
        "slug": "09-sink-fountain",
        "title": "The Sink Fountain",
        "location": "tiled apartment kitchen at evening, bright overhead light",
        "props": "a wrench on the wet floor, towels everywhere, and a steady vertical geyser of water shooting from the kitchen sink",
        "ambient": ["loud spraying water", "water splashing on tile", "pipes rattling"],
        "bg_motion": "water spraying continuously upward from the sink faucet",
        "clip1": [
            ("0-3s", "Medium", "LUCIA", "stands soaked, pointing at the geyser", "I thought you fixed the sink?!"),
            ("3-5s", "Close-up", "DANTE", "watches the water calmly, holding a wrench", "Mm. Upgraded it."),
            ("5-9s", "Two-shot", "LUCIA", "shouts over the spray", "There is a fountain in our kitchen!"),
            ("9-12s", "Close-up", "DANTE", "extends one hand toward the mist", "Mm. Very relaxing."),
            ("12-15s", "Medium", "LUCIA", "wipes water off her blazer in rage", "The ceiling is dripping!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in holding a tiny paper umbrella", "Bro. You built a water feature?!"),
            ("3-6s", "Close-up", "DANTE", "nods with zen calm", "Mm. Good feng shui."),
            ("6-10s", "Two-shot", "ROCCO", "tosses a coin into the sink", "I made a wish."),
            ("10-15s", "Wide", "DANTE", "tosses a coin too while Lucia stares straight into the camera", "Mm. It's already working."),
        ],
    },
    {
        "id": 10,
        "slug": "10-music-fridge",
        "title": "The Musical Fridge",
        "location": "modern kitchen at night, cool blue light glowing from a tall dark refrigerator",
        "props": "a completely empty fridge interior with glowing speaker grilles and an ice tray",
        "ambient": ["electronic bass beat", "fridge compressor hum", "kitchen silence"],
        "bg_motion": "faint blue LED light pulsing on the fridge door",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "opens the fridge door to reveal zero food", "This fridge doesn't even get cold?!"),
            ("3-5s", "Close-up", "DANTE", "nods slowly to an invisible beat", "Mm. Great bass though."),
            ("5-9s", "Two-shot", "LUCIA", "points at the warm milk carton", "The milk is seventy degrees!"),
            ("9-12s", "Close-up", "DANTE", "places a hand on the fridge door", "Mm. Feel the subwoofer."),
            ("12-15s", "Medium", "LUCIA", "slams the door shut in disbelief", "We need groceries!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in bobbing his head", "Bro. Is the fridge dropping a mixtape?"),
            ("3-6s", "Close-up", "DANTE", "leans against the fridge", "Mm. Surround sound."),
            ("6-10s", "Two-shot", "ROCCO", "grabs the warm milk like a microphone", "This kitchen is a club!"),
            ("10-15s", "Wide", "DANTE", "nods as Rocco dances while Lucia unplugs the wall cord", "Mm. VIP section."),
        ],
    },
    {
        "id": 11,
        "slug": "11-vacation-mower",
        "title": "Vacation Lawnmower",
        "location": "small tropical hotel lobby with palm plants at afternoon, sunny glass doors",
        "props": "two rolling suitcases, a bright red push lawnmower parked by the front desk, and a wooden check-in counter",
        "ambient": ["lobby fountain trickle", "rolling suitcase wheels", "muffled tropical birds"],
        "bg_motion": "palm fronds swaying outside the glass lobby doors",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "points at the red lawnmower beside their bags", "Why did you pack a lawnmower?!"),
            ("3-5s", "Close-up", "DANTE", "holds the mower handle calmly", "Mm. Checked it free."),
            ("5-9s", "Two-shot", "LUCIA", "waves her hotel keycard", "We are staying at a hotel!"),
            ("9-12s", "Close-up", "DANTE", "looks out at the hotel courtyard", "Mm. Rough edges out there."),
            ("12-15s", "Medium", "LUCIA", "presses both palms to her forehead", "You left my suitcase home!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks through the lobby doors in a floral shirt", "Bro. You brought the Honda?!"),
            ("3-6s", "Close-up", "DANTE", "pats the mower engine", "Mm. Never leave family."),
            ("6-10s", "Two-shot", "ROCCO", "wipes a tear, nodding proudly", "The grass here needs us."),
            ("10-15s", "Wide", "DANTE", "pushes the mower toward the pool while Lucia drops her bags", "Mm. Starting with hole nine."),
        ],
    },
    {
        "id": 12,
        "slug": "12-rims-no-car",
        "title": "Sold the Car for Rims",
        "location": "empty concrete apartment parking garage at dusk, flickering fluorescent ceiling tubes",
        "props": "an empty painted parking space #14 and four shiny oversized chrome car rims stacked neatly on the concrete",
        "ambient": ["garage echo", "flickering light buzz", "distant car horn"],
        "bg_motion": "a fluorescent light tube flickering faintly above",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "points at the empty parking spot", "Where is our Honda Civic?!"),
            ("3-5s", "Close-up", "DANTE", "polishes one of the stacked chrome rims", "Mm. Sold it."),
            ("5-9s", "Two-shot", "LUCIA", "gestures at the four loose rims", "Then what are these for?!"),
            ("9-12s", "Close-up", "DANTE", "stands beside the stack with pride", "Mm. Twenty-two inch spinners."),
            ("12-15s", "Medium", "LUCIA", "stares at the empty concrete space", "We have no car!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "runs up and drops to his knees by the rims", "Bro. Are those real chrome?!"),
            ("3-6s", "Close-up", "DANTE", "spins one rim with one finger", "Mm. Clean."),
            ("6-10s", "Two-shot", "ROCCO", "gazes into his reflection in the hubcap", "We can walk and roll these."),
            ("10-15s", "Wide", "DANTE", "picks up a rim like a steering wheel while Lucia walks back to the elevator", "Mm. Zero gas money."),
        ],
    },
    {
        "id": 13,
        "slug": "13-four-day-flight",
        "title": "The Four-Day Flight",
        "location": "fluorescent airport terminal gate waiting area at 3 AM, empty rows of plastic chairs",
        "props": "a dark departure screen, a vending machine, and two tiny backpacks on the floor",
        "ambient": ["terminal HVAC drone", "distant rolling luggage", "muffled PA chime"],
        "bg_motion": "airport janitor cart rolling slowly far down the concourse",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "stares at her phone itinerary in horror", "We have six layovers in four days?!"),
            ("3-5s", "Close-up", "DANTE", "sits calmly in a plastic gate chair", "Mm. Saved eighty dollars."),
            ("5-9s", "Two-shot", "LUCIA", "points at the empty terminal", "We're flying through Alaska to reach Miami!"),
            ("9-12s", "Close-up", "DANTE", "unwraps a dry cracker", "Mm. Free peanuts twice."),
            ("12-15s", "Medium", "LUCIA", "sits down slowly, staring into the void", "My vacation ends Tuesday!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "jogs up wearing a neck pillow", "Bro. We get to see six airports?!"),
            ("3-6s", "Close-up", "DANTE", "checks his watch calmly", "Mm. World tour."),
            ("6-10s", "Two-shot", "ROCCO", "pumps both fists happily", "I brought three neck pillows!"),
            ("10-15s", "Wide", "DANTE", "leans back as Rocco sits beside him and Lucia lies flat across three chairs", "Mm. First class mindset."),
        ],
    },
    {
        "id": 14,
        "slug": "14-three-massage-chairs",
        "title": "Three Massage Chairs",
        "location": "cramped apartment living room at night, dim blue TV glow",
        "props": "zero sofa, replaced by three giant black leather robotic massage chairs crammed side by side in a row",
        "ambient": ["mechanical motor hum", "leather creaking", "low air-compressor hiss"],
        "bg_motion": "chair footrests slowly rising and lowering in sync",
        "clip1": [
            ("0-3s", "Medium", "LUCIA", "stands squeezed between the wall and the chairs", "Where did our couch go?!"),
            ("3-5s", "Close-up", "DANTE", "vibrates slightly in the middle chair", "Mm. Zero gravity mode."),
            ("5-9s", "Two-shot", "LUCIA", "tries to walk past and bumps a footrest", "Why are there three of them?!"),
            ("9-12s", "Close-up", "DANTE", "closes his eyes peacefully", "Mm. For guests."),
            ("12-15s", "Medium", "LUCIA", "looks at the blocked hallway", "We can't open the bathroom door!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "climbs over a chair back into seat three", "Bro. Does it squeeze the calves?!"),
            ("3-6s", "Close-up", "DANTE", "nods slowly as his shoulders vibrate", "Mm. Deep tissue."),
            ("6-10s", "Two-shot", "ROCCO", "closes his eyes in pure bliss", "I'm never standing up again."),
            ("10-15s", "Wide", "DANTE", "turns on seat one for Lucia while she turns around and leaves", "Mm. Seat two is yours."),
        ],
    },
    {
        "id": 15,
        "slug": "15-bread-to-grill",
        "title": "Bread Run Grill",
        "location": "small apartment balcony or kitchen doorway at dusk, warm orange sunset light",
        "props": "an empty bread basket on the counter and a massive stainless-steel six-burner barbecue grill wedged in the doorway",
        "ambient": ["metal lid clanking", "distant evening traffic", "crickets chirping"],
        "bg_motion": "sunset light casting long shadows across the floor",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "looks from the grill to Dante's empty hands", "I sent you for sourdough bread!"),
            ("3-5s", "Close-up", "DANTE", "opens the shiny grill lid slowly", "Mm. Store had a display."),
            ("5-9s", "Two-shot", "LUCIA", "points at the six huge burners", "We don't have a backyard!"),
            ("9-12s", "Close-up", "DANTE", "tests the igniter knob", "Mm. Open a window."),
            ("12-15s", "Medium", "LUCIA", "stares at him silently, holding butter", "Where is the bread?!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in wearing an apron and holding tongs", "Bro. Six burners?!"),
            ("3-6s", "Close-up", "DANTE", "nods proudly over the stainless steel", "Mm. Sear station included."),
            ("6-10s", "Two-shot", "ROCCO", "clicks the tongs twice, tearing up", "We're grilling tonight."),
            ("10-15s", "Wide", "DANTE", "hands Rocco a spatula while Lucia grabs the fire extinguisher", "Mm. Toast the butter."),
        ],
    },
    {
        "id": 16,
        "slug": "16-gas-station-anniversary",
        "title": "Gas Station Anniversary",
        "location": "bright fluorescent gas station parking lot at night, wet asphalt reflecting neon pumps",
        "props": "a fuel pump, a plastic folding table with two paper hot dog trays, and a flickering red candle on the hood of a sedan",
        "ambient": ["neon sign buzz", "distant highway cars", "plastic bag rustling"],
        "bg_motion": "overhead gas station canopy lights humming in the night",
        "clip1": [
            ("0-3s", "Medium", "LUCIA", "stands in heels beside fuel pump four", "This is our anniversary dinner?!"),
            ("3-5s", "Close-up", "DANTE", "lights a tiny candle by the roller grill", "Mm. Happy three years."),
            ("5-9s", "Two-shot", "LUCIA", "points at the gas station sign", "You said French cuisine!"),
            ("9-12s", "Close-up", "DANTE", "holds up a foil-wrapped hot dog", "Mm. Dijon mustard inside."),
            ("12-15s", "Medium", "LUCIA", "stares at the slushie machine in silence", "I wore a blazer!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks out from the minimart holding two blue slushies", "Bro. The nacho cheese is fresh!"),
            ("3-6s", "Close-up", "DANTE", "nods gratefully", "Mm. Five-star service."),
            ("6-10s", "Two-shot", "ROCCO", "hands a slushie over like champagne", "To many more years."),
            ("10-15s", "Wide", "DANTE", "clinks plastic cups with Rocco while Lucia walks toward a bus stop", "Mm. Table for three."),
        ],
    },
    {
        "id": 17,
        "slug": "17-course-on-courses",
        "title": "Course on Courses",
        "location": "plain bedroom desk at night, harsh laptop screen glow",
        "props": "a dark laptop, a cheap plastic ring light, and a whiteboard with giant arrows drawn between empty boxes",
        "ambient": ["keyboard typing", "ring light buzz", "quiet room hum"],
        "bg_motion": "ring light reflecting steadily in Dante's round glasses",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "reads his laptop receipt over his shoulder", "You paid two thousand for a course?!"),
            ("3-5s", "Close-up", "DANTE", "nods wisely at the dark screen", "Mm. Investing in myself."),
            ("5-9s", "Two-shot", "LUCIA", "points at the title on the receipt", "It teaches you how to buy courses!"),
            ("9-12s", "Close-up", "DANTE", "takes a slow note on a sticky pad", "Mm. Module one is mindset."),
            ("12-15s", "Medium", "LUCIA", "stares at the whiteboard in pain", "What does that even mean?!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "bursts in holding a notebook", "Bro. Did he unlock the gold tier?!"),
            ("3-6s", "Close-up", "DANTE", "pushes his glasses up", "Mm. Platinum mastermind."),
            ("6-10s", "Two-shot", "ROCCO", "whispers in pure reverence", "Teach me how to enroll."),
            ("10-15s", "Wide", "DANTE", "points at a blank whiteboard box while Lucia shuts the laptop", "Mm. Only nine-ninety-nine."),
        ],
    },
    {
        "id": 18,
        "slug": "18-dog-podcast",
        "title": "Podcast With the Dog",
        "location": "small spare room converted into a dark podcast studio at night, warm desk lamp",
        "props": "two oversized studio microphones on boom arms, foam tiles on the wall, and a golden retriever sitting in a chair wearing headphones",
        "ambient": ["soft mic static hum", "dog breathing gently", "chair squeak"],
        "bg_motion": "the dog blinking slowly with crooked headphones on",
        "clip1": [
            ("0-3s", "Medium", "LUCIA", "opens the door and sees the dog on mic", "You started a podcast with the dog?!"),
            ("3-5s", "Close-up", "DANTE", "speaks seriously into his boom mic", "Mm. Episode forty-two."),
            ("5-9s", "Two-shot", "LUCIA", "points at the golden retriever", "He can't even talk!"),
            ("9-12s", "Close-up", "DANTE", "nods toward the dog", "Mm. Great listener."),
            ("12-15s", "Medium", "LUCIA", "looks at the four-hundred-dollar microphones", "Who is listening to this?!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "tiptoes in holding a tiny mug", "Bro. Did he drop a hot take?!"),
            ("3-6s", "Close-up", "DANTE", "checks the audio interface calmly", "Mm. Barked at the mailman."),
            ("6-10s", "Two-shot", "ROCCO", "nods deeply, genuinely moved", "Someone had to say it."),
            ("10-15s", "Wide", "DANTE", "gives the dog a thumbs up while Lucia quietly closes the door", "Mm. Hit subscribe."),
        ],
    },
    {
        "id": 19,
        "slug": "19-living-room-hoop",
        "title": "Living Room Hoop",
        "location": "apartment living room at afternoon, bright window light",
        "props": "a cracked plaster wall, a dented lamp on the floor, and a full-size orange basketball hoop bolted above the doorway",
        "ambient": ["basketball dribbling echo", "floorboards thudding", "distant sirens"],
        "bg_motion": "net swaying slightly beneath the orange rim",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "points at the bolted hoop and cracked wall", "You bolted a basketball hoop inside?!"),
            ("3-5s", "Close-up", "DANTE", "dribbles once slowly", "Mm. Home court advantage."),
            ("5-9s", "Two-shot", "LUCIA", "picks up the dented ceiling lamp", "We rent this apartment!"),
            ("9-12s", "Close-up", "DANTE", "shoots an effortless hook shot", "Mm. Bank is open."),
            ("12-15s", "Medium", "LUCIA", "watches the ball bounce off the TV", "Our security deposit!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "runs in wearing a sweatband", "Bro. Regulation height?!"),
            ("3-6s", "Close-up", "DANTE", "catches the rebound one-handed", "Mm. Ten feet."),
            ("6-10s", "Two-shot", "ROCCO", "bounces eagerly on his toes", "Run two-on-zero!"),
            ("10-15s", "Wide", "DANTE", "lob-passes to Rocco while Lucia ducks for cover", "Mm. Alley-oop."),
        ],
    },
    {
        "id": 20,
        "slug": "20-lemonade-investment",
        "title": "Lemonade Stand Equity",
        "location": "quiet suburban sidewalk at afternoon, sunny suburban trees",
        "props": "a wobbly wooden lemonade stand made of scrap planks, a plastic pitcher, and a handmade cardboard sign with no letters",
        "ambient": ["suburban birds", "ice clinking in pitcher", "distant passing car"],
        "bg_motion": "tree leaves rustling lightly above the stand",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "shows a bank transfer screen to Dante", "You wired our savings to Greg?!"),
            ("3-5s", "Close-up", "DANTE", "sips from a tiny paper cup", "Mm. Seed round."),
            ("5-9s", "Two-shot", "LUCIA", "points at the wobbly wooden stand", "It's a lemonade stand!"),
            ("9-12s", "Close-up", "DANTE", "inspects a lemon seriously", "Mm. Disrupting citrus."),
            ("12-15s", "Medium", "LUCIA", "stares at the plastic pitcher in disbelief", "Greg is thirty-four!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks up wearing a crooked paper visor", "Bro. Did we secure twenty percent?!"),
            ("3-6s", "Close-up", "DANTE", "nods slowly, holding his tiny cup", "Mm. Preferred shares."),
            ("6-10s", "Two-shot", "ROCCO", "looks toward the empty street, hyped", "I smell a franchise."),
            ("10-15s", "Wide", "DANTE", "pours Rocco a cup while Lucia sits on the curb in defeat", "Mm. Going public Friday."),
        ],
    },
    {
        "id": 21,
        "slug": "21-giant-chair-trip",
        "title": "The Giant Chair Road Trip",
        "location": "empty dusty roadside lot at golden hour, warm orange sky",
        "props": "a parked dusty sedan, a roadside guardrail, and a thirty-foot tall wooden rocking chair towering in the empty lot",
        "ambient": ["highway wind", "crickets chirping", "camera shutter click"],
        "bg_motion": "dry grass swaying gently around the giant chair legs",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "points up at the towering wooden chair", "We drove nine hours for a chair?!"),
            ("3-5s", "Close-up", "DANTE", "tilts his head back calmly", "Mm. World's biggest."),
            ("5-9s", "Two-shot", "LUCIA", "checks her suitcase in the trunk", "You said we were seeing mountains!"),
            ("9-12s", "Close-up", "DANTE", "squints up at the wooden armrests", "Mm. Look at the craftsmanship."),
            ("12-15s", "Medium", "LUCIA", "stares silently at the empty gravel lot", "There isn't even a bathroom!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "steps out of the car, jaw wide open", "Bro. That lumbar is insane."),
            ("3-6s", "Close-up", "DANTE", "nods with quiet awe", "Mm. Solid oak."),
            ("6-10s", "Two-shot", "ROCCO", "takes a selfie from the ground", "Worth every mile."),
            ("10-15s", "Wide", "DANTE", "folds his arms in front of the chair while Lucia gets back in the car", "Mm. Next stop: giant spoon."),
        ],
    },
    {
        "id": 22,
        "slug": "22-school-horse",
        "title": "The School Pickup Horse",
        "location": "suburban school pickup curb at afternoon, bright overcast sky",
        "props": "orange traffic cones along the curb, parked minivans in the background, and a brown horse tied to a lamppost",
        "ambient": ["horse snorting", "distant school bell", "passing minivan engines"],
        "bg_motion": "the brown horse flicking its tail slowly",
        "clip1": [
            ("0-3s", "Wide", "LUCIA", "points frantically at the horse by the curb", "Why did you bring a horse to pickup?!"),
            ("3-5s", "Close-up", "DANTE", "adjusts the leather saddle calmly", "Mm. Car is in the shop."),
            ("5-9s", "Two-shot", "LUCIA", "looks down the line of minivans", "Every parent is staring at us!"),
            ("9-12s", "Close-up", "DANTE", "pats the horse's neck", "Mm. Zero emissions."),
            ("12-15s", "Medium", "LUCIA", "points at the curb cones", "Where did you even rent this?!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "runs up wearing cowboy boots over his tracksuit", "Bro. How much horsepower?!"),
            ("3-6s", "Close-up", "DANTE", "deadpans without blinking", "Mm. One."),
            ("6-10s", "Two-shot", "ROCCO", "pets the horse with starry eyes", "She's a beauty."),
            ("10-15s", "Wide", "DANTE", "mounts the saddle while Lucia walks home alone", "Mm. Saddle up."),
        ],
    },
    {
        "id": 23,
        "slug": "23-family-tracksuits",
        "title": "Matching Tracksuits",
        "location": "living room with framed family photos on the wall at afternoon, soft indoor lighting",
        "props": "four open cardboard clothing boxes on the coffee table and folded neon-green tracksuits stacked high",
        "ambient": ["nylon zipper zipping", "cardboard rustling", "quiet room hum"],
        "bg_motion": "ceiling fan shadows moving softly across the carpet",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "holds up a shiny green nylon tracksuit", "You bought twelve matching tracksuits?!"),
            ("3-5s", "Close-up", "DANTE", "zips his blazer-free neck calmly", "Mm. Family uniform."),
            ("5-9s", "Two-shot", "LUCIA", "points at the smaller boxes", "Even for my parents?!"),
            ("9-12s", "Close-up", "DANTE", "checks a tag with pride", "Mm. Breathable polyester."),
            ("12-15s", "Medium", "LUCIA", "tosses the tracksuit back into the box", "We're going to a funeral!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "steps out already wearing an identical green tracksuit", "Bro. Look how sharp we look."),
            ("3-6s", "Close-up", "DANTE", "nods slowly at Rocco's stripes", "Mm. Peak cohesion."),
            ("6-10s", "Two-shot", "ROCCO", "pops his collar with emotion", "I finally belong."),
            ("10-15s", "Wide", "DANTE", "hands Lucia a folded tracksuit while she steps backward out the door", "Mm. Put it on."),
        ],
    },
    {
        "id": 24,
        "slug": "24-hottub-interview",
        "title": "Hot Tub Job Interview",
        "location": "wooden backyard deck at afternoon, cool overcast light",
        "props": "a bubbling wooden hot tub on the deck, an open laptop balanced on a plastic stool, and a folded dress shirt on a railing",
        "ambient": ["hot tub jets bubbling", "distant backyard birds", "soft water sloshing"],
        "bg_motion": "steam rising steadily from the bubbling hot tub water",
        "clip1": [
            ("0-3s", "Medium", "LUCIA", "rushes onto the deck, pointing at the tub", "You're taking a job interview in there?!"),
            ("3-5s", "Close-up", "DANTE", "sits neck-deep in bubbles, wearing round glasses", "Mm. Power move."),
            ("5-9s", "Two-shot", "LUCIA", "points at the webcam on the stool", "The hiring manager can see steam!"),
            ("9-12s", "Close-up", "DANTE", "nods calmly toward the laptop", "Mm. Shows I'm relaxed."),
            ("12-15s", "Medium", "LUCIA", "mouths silently in pure panic", "You're shirtless!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks onto the deck holding two towels", "Bro. Did you ask for six figures?!"),
            ("3-6s", "Close-up", "DANTE", "gives a tiny nod from the bubbles", "Mm. Plus spa stipend."),
            ("6-10s", "Two-shot", "ROCCO", "whispers hyped from beside the tub", "Total alpha energy."),
            ("10-15s", "Wide", "DANTE", "turns up the bubbles while Lucia slams the laptop shut", "Mm. Cultural fit."),
        ],
    },
    {
        "id": 25,
        "slug": "25-wifi-tattoo",
        "title": "The Wi-Fi Tattoo",
        "location": "bright apartment kitchen counter at afternoon, soft daylight",
        "props": "a white plastic router on the counter, a roll of paper towels, and clear plastic wrap around Dante's forearm",
        "ambient": ["fridge hum", "coffee maker drip", "distant street noise"],
        "bg_motion": "blinking green light on the router in the background",
        "clip1": [
            ("0-3s", "Close-up", "LUCIA", "grabs Dante's wrapped forearm in shock", "You tattooed the Wi-Fi password?!"),
            ("3-5s", "Close-up", "DANTE", "looks calmly at his arm", "Mm. Never forget it."),
            ("5-9s", "Two-shot", "LUCIA", "points at the router on the counter", "We're switching providers next week!"),
            ("9-12s", "Close-up", "DANTE", "shrugs slightly", "Mm. Keep the same password."),
            ("12-15s", "Medium", "LUCIA", "squints at the numbers on his arm", "You spelled Guest wrong!"),
        ],
        "clip2": [
            ("0-3s", "Medium", "ROCCO", "walks in holding his phone up", "Bro. Let me scan your arm."),
            ("3-6s", "Close-up", "DANTE", "holds his forearm out flat", "Mm. Five bars."),
            ("6-10s", "Two-shot", "ROCCO", "gasps as his phone connects", "It actually worked!"),
            ("10-15s", "Wide", "DANTE", "shakes Rocco's hand while Lucia unplugs the router", "Mm. Human hotspot."),
        ],
    },
]


def render_cast_prompts() -> str:
    lines = ["# Cast Turnaround Sheet Prompts (Nano Banana 2 · 4:3 · 2K)\n"]
    for name, info in CAST.items():
        prompt = (
            f"Original character, early-2000s console game cutscene model (PS2 era): "
            f"low polygon count with visible flat facets, blurry low-resolution textures, "
            f"slightly stiff game proportions, flat baked lighting. "
            f"Role: {info['role']}. {info['desc']}. Wearing {info['outfit']}. "
            f"Expression: {info['expression']}. "
            f"Turnaround sheet on a plain white background: full body from the front, "
            f"from the side and from the back, plus a large chest-up portrait on the right. "
            f"Same character and outfit in every view. No text, no labels, no logos."
        )
        lines.append(f"## {name}\n```\n{prompt}\n```\n")
    return "\n".join(lines)


def render_location_prompt(ep: dict) -> str:
    return (
        f"Location from an early-2000s console game cutscene (PS2 era): "
        f"low polygon count with visible flat facets, blurry low-resolution textures, "
        f"flat baked lighting. {ep['location']}. "
        f"From left to right: {ep['props']}. "
        f"Deadpan comedic sitcom feeling. Empty, no people, no text, no logos."
    )


def render_clip_prompt(ep: dict, clip_num: int) -> str:
    shots = ep[f"clip{clip_num}"]
    if clip_num == 1:
        chars = (
            f"- LUCIA = @Image1. Same face, hair and outfit as the reference: {CAST['LUCIA']['recap']}. "
            f"{CAST['LUCIA']['personality']}. Voice: {CAST['LUCIA']['voice']}.\n"
            f"- DANTE = @Image2. Same face, hair and outfit as the reference: {CAST['DANTE']['recap']}. "
            f"{CAST['DANTE']['personality']}. Voice: {CAST['DANTE']['voice']}.\n"
            f"Keep everyone consistent in every shot."
        )
        setting_ref = "@Image3"
    else:
        chars = (
            f"- ROCCO = @Image1. Same face, hair and outfit as the reference: {CAST['ROCCO']['recap']}. "
            f"{CAST['ROCCO']['personality']}. Voice: {CAST['ROCCO']['voice']}.\n"
            f"- DANTE = @Image2. Same face, hair and outfit as the reference: {CAST['DANTE']['recap']}. "
            f"{CAST['DANTE']['personality']}. Voice: {CAST['DANTE']['voice']}.\n"
            f"- LUCIA = @Image3, silent in this scene. She never speaks.\n"
            f"Keep everyone consistent in every shot."
        )
        setting_ref = "@Image4"

    shot_lines = []
    for idx, (ts, framing, speaker, action, line) in enumerate(shots):
        suffix = " Cut to black." if idx == len(shots) - 1 else ""
        shot_lines.append(f'[{ts}] {framing}: {speaker} {action} and says: "{line}"{suffix}')

    ambient_str = ", ".join(ep["ambient"])
    return (
        f"15-second vertical scene, {len(shots)} shots with clean cuts. "
        f"Early-2000s console game cutscene look: low-poly characters, pixelated textures, flat baked lighting. "
        f"Match the faces and style of the references exactly.\n\n"
        f"CHARACTERS\n{chars}\n\n"
        f"SETTING\nThe {ep['location']} of {setting_ref}. {ep['props']}. Background: {ep['bg_motion']}.\n\n"
        f"SHOTS\n" + "\n".join(shot_lines) + "\n\n"
        f"AUDIO\n{ambient_str}. Quieter under dialogue. Every line is spoken on screen by the character "
        f"who says it, with visible lip movement, no voice-over. Accurate lip-sync. All dialogue in English with American accents.\n\n"
        f"AVOID\nNo subtitles or text, no readable text on screens or signs, no logos, no music, no extra dialogue."
    )


def build_episode(ep: dict, base_dir: Path) -> Path:
    ep_dir = base_dir / "episodes" / ep["slug"]
    prompts_dir = ep_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)

    (prompts_dir / "location.txt").write_text(render_location_prompt(ep) + "\n", encoding="utf-8")
    (prompts_dir / "clip1.txt").write_text(render_clip_prompt(ep, 1) + "\n", encoding="utf-8")
    (prompts_dir / "clip2.txt").write_text(render_clip_prompt(ep, 2) + "\n", encoding="utf-8")

    hook = ep["clip1"][0][4]
    punchline = ep["clip1"][1][4]
    hashtags = ["#Shorts", "#PS2", "#AISitcom", "#Comedy", "#RetroGaming", "#LowPoly", "#3DAnimation"]
    yt_title = f'{ep["title"]} — "{punchline}" #Shorts'[:100]
    yt_desc = (
        f'{hook} Would you forgive this?\n\n'
        f'Episode: {ep["title"]}\n'
        f'Cast: Dante ("Mm."), Rocco, Lucia\n\n'
        + " ".join(hashtags)
    )

    # Build structured dialogue manifest for automated SRT fallback & API orchestration
    meta = {
        "slug": ep["slug"],
        "title": ep["title"],
        "location": ep["location"],
        "props": ep["props"],
        "caption": f"{hook} — would you forgive this?",
        "youtube_title": yt_title,
        "youtube_description": yt_desc,
        "youtube_tags": [h.lstrip("#") for h in hashtags] + ["ps2 cutscene", "sitcom", "ai video"],
        "clip1_lines": [{"time": s[0], "speaker": s[2], "text": s[4]} for s in ep["clip1"]],
        "clip2_lines": [{"time": s[0], "speaker": s[2], "text": s[4]} for s in ep["clip2"]],
    }
    (ep_dir / "episode.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return ep_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate PS2 sitcom episode prompts & workspaces.")
    parser.add_argument("--all-ideas", action="store_true", help="Generate all 25 idea workspaces.")
    parser.add_argument("--idea", type=int, help="Generate a specific idea number (1-25).")
    parser.add_argument("--slug", help="Custom episode slug.")
    parser.add_argument("--title", help="Custom episode title.")
    parser.add_argument("--location", help="Custom location description.")
    parser.add_argument("--props", help="Custom joke props.")
    args = parser.parse_args()

    cast_dir = BASE_DIR / "cast"
    cast_dir.mkdir(parents=True, exist_ok=True)
    (cast_dir / "cast_sheets.md").write_text(render_cast_prompts(), encoding="utf-8")

    if args.all_ideas:
        for ep in IDEAS:
            build_episode(ep, BASE_DIR)
        print(f"Generated {len(IDEAS)} episode workspaces in {BASE_DIR / 'episodes'}")
        return

    if args.idea is not None:
        match = next((e for e in IDEAS if e["id"] == args.idea), None)
        if not match:
            raise SystemExit(f"Idea #{args.idea} not found (valid: 1-{len(IDEAS)})")
        out = build_episode(match, BASE_DIR)
        print(f"Generated episode workspace: {out}")
        return

    if args.slug:
        clean_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", args.slug).strip("-").lower()
        custom = {
            "id": 0,
            "slug": clean_slug,
            "title": args.title or clean_slug.replace("-", " ").title(),
            "location": args.location or "small apartment living room at night, flat overhead lamp light",
            "props": args.props or "a questionable purchase sitting in the middle of the room",
            "ambient": ["room hum", "distant street traffic", "light footsteps"],
            "bg_motion": "dust motes drifting under the ceiling light",
            "clip1": [
                ("0-3s", "Close-up", "LUCIA", "points at the purchase", "What did you just buy?!"),
                ("3-6s", "Close-up", "DANTE", "nods calmly", "Mm. Essential upgrade."),
                ("6-11s", "Two-shot", "LUCIA", "stares at him", "We didn't need this!"),
                ("11-15s", "Close-up", "DANTE", "stays deadpan", "Mm. You'll thank me."),
            ],
            "clip2": [
                ("0-4s", "Medium", "ROCCO", "walks in smiling", "Bro. That thing is sick."),
                ("4-8s", "Close-up", "DANTE", "nods slowly", "Mm. Best decision."),
                ("8-15s", "Wide", "ROCCO", "hugs Dante while Lucia facepalms", "Mm. Legend."),
            ],
        }
        out = build_episode(custom, BASE_DIR)
        print(f"Generated custom episode workspace: {out}")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
