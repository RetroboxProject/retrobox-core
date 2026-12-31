"""Tools to tidy up and cut down a folder of ROMs (``retrobox-romtools``).

* ``m3u`` writes the playlists of the games of several discs (:mod:`.m3u`);
* ``chd`` converts disc images to CHD and back with chdman (:mod:`.chd`);
* ``export-favorites`` copies the favorite games to another folder, to make a
  smaller ROM set for another device (:mod:`.favorites`).

They only need the standard library, and work with the ROM folders of
Retrobox, RetroBat and Batocera.
"""
