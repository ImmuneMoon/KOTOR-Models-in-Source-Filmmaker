# kotor_attach_to_hand.py - SFM right-click script (Animation Set Editor, two controls selected).
# Private KOTOR conversions made from your own game; never upload or share.
#
# Select the target bone first (a character's `rhand` or `lhand`), then ctrl-select the
# weapon's `rootTransform`, right-click and run this. The weapon snaps onto the bone with
# NO offset and follows it from then on.
#
# Why zero offset: KOTOR weapon models are built relative to the hand hook they hang from in
# the game, so their origin already sits in the palm. SFM's stock constraint_parent keeps the
# weapon wherever it currently floats (maintain offset), which is wrong for these.
sfm.ParentConstraint( mo=False )
