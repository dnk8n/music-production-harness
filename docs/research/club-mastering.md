<!--
Research for Dean, 2026-12-12: the club mastering claims Dean collected, each
checked against the page it came from and against primary sources (Spotify,
Pioneer DJ, iZotope's chart measurements, the AES's streaming guidance), then
read from the booth: the CDJ-2000 and the Xone:92 by their makers' figures,
after Dean asked for mastering made for a competent DJ playing out. What mph
does with it is in spec/components/mastering.md (REQ-MST-01 and REQ-MST-05 to
REQ-MST-07); the spec wins wherever the two differ. What a player reads from a
file was added on 2026-12-23 (REQ-MST-12, REQ-MST-13).
-->

# How loud to master for the club, checked

Dean collected a set of claims about mastering for CDJs and clubs and asked
for them to be checked before they change the project. Most hold. Two need
correcting: the short-term numbers belong to a quieter kind of master than
the integrated ones, and the -1 dBTP rule belongs to streaming, not to club
files. Dean then asked for mastering that stays true to a track's dynamic
range and quality when a competent DJ plays it out on gear such as a CDJ-2000
and a Xone:92 MK2, with streaming second; the gear's own figures are checked
at the end. The upshot: a track's main master is its club master, at -8 LUFS
and no louder, with true peaks at or under -0.3 dBTP, opening up to -9 rather
than squashing its loudest moments, and a streaming master at -14 LUFS and
-1 dBTP is made only for a track that goes to streaming services.

| Claim | Verdict | In mph |
|---|---|---|
| Club masters at -9 to -7 LUFS integrated | Holds: dance chart releases average -8.3 | club master at -8 LUFS, ±0.5, or -9 rather than squashed (REQ-MST-06) |
| True peaks at -0.5 to -0.1 dBTP | Holds for club files, which are lossless; -1 dBTP is for lossy streaming | club -0.3 dBTP, streaming -1 (REQ-MST-05, 06) |
| CDJs don't normalise playback | Mostly: rekordbox's Auto Gain is optional, and Pioneer DJ says to set trims by ear | the club master carries its own level (REQ-MST-06) |
| Past -7 LUFS costs transients; short-term -9 to -11 keeps them open | Loudness does cost punch, but -9 to -11 short-term is a quieter lane: a -8 LUFS master's loudest section sits near -6 | the report gives the loudest 3 seconds (REQ-MST-07) |
| Protect the contrast between breakdown and drop | Holds, with no standard number | the report gives the loudness range (REQ-MST-07) |
| Share the work before the limiter | Holds, with no numbers here; [warmth-and-depth.md](warmth-and-depth.md) has some | warmth, glue and a clipper before mph's limiter (REQ-MST-10), and Renoise's Bus Compressor before its Maximizer (REQ-MST-01) |
| Compare with real tracks at matched loudness | Holds | takes play at matched loudness (REQ-FBK-01), and take comparisons level each part against its own mix (REQ-MIX-05) |
| -7 to -6 LUFS for house (Reddit) | An anecdote | not adopted |
| A club master apart from the streaming one (Weapon Sounds) | Holds on Spotify's own terms; the page itself couldn't be read | the club master is a track's main one, a streaming master only for streaming (REQ-MST-06) |
| 24-bit WAV or AIFF at 44.1 or 48 kHz | Holds; some WAV files fail on CDJs | 48 kHz / 24-bit AIFF, as before (ADR-0003) |
| Test on loud speakers | Holds; no number replaces it | BM-MST-01's "nothing distorts on a big system" |

## The claims, one by one

### Club masters at -9 to -7 LUFS integrated (or -8.5 to -7.5)

**Holds.** iZotope measured the top ten of Billboard's Hot Dance/Electronic
chart (March 2024): -6.2 to -11.3 LUFS integrated, -8.3 on average, seven of
the ten between -7.0 and -9.1 [1]. Its study of the 54 songs that reached the
Billboard Global 200 top ten in the first half of 2024 found the same
average, -8.3 LUFS ±1 [2]. Mastering The Mix's table puts club play at -6 to
-9 LUFS [3]. So mph's club master aims at -8 LUFS, within 0.5 LU: the middle
of the narrower lane, where measured dance releases sit.

### True peaks at -0.5 to -0.1 dBTP

**Holds for club files.** The -1 dBTP rule comes from streaming. Spotify says
its -1 dBTP is "best for lossy formats (Ogg/Vorbis and AAC)", so that
transcoding adds no distortion, and asks a master louder than -14 LUFS to
keep true peaks under -2 dBTP [4]. A WAV or AIFF file played from a USB stick
goes through no codec. iZotope's mastering engineer keeps true peaks "below
about -0.1 to -0.3 dBTP" [2], and Mastering The Mix lists -0.1 dBTP for club
play [3]. Chart masters often ignore all of it: five of the nine dance chart
songs with a figure peak above 0 dBTP, up to +1.5 [1].

The CDJ-3000 does all its processing at 96 kHz / 32-bit float [5], so the
peaks between a 48 kHz file's samples become samples inside it. Keeping true
peaks a little under full scale keeps those under it too. mph's club master
holds -0.3 dBTP, the middle of the claimed range, measured on the file as
delivered (48 kHz, 4x oversampled). The streaming master keeps -1 dBTP.

### CDJs don't normalise playback

**Mostly true.** The Pioneer DJ manuals checked (CDJ-2000NXS2 and XDJ-XZ)
list no loudness normalisation or automatic gain among their settings [6]
[7]. rekordbox has an Auto Gain preference that gives each track a trim,
which can be moved by hand. Pioneer DJ's own support answer says it "isn't
the 'Be all / End all'" and that DJs should still audition tracks to set the
trim [8]. Whether it is on by default, and whether a CDJ-3000 applies it,
wasn't found in an official source. So nothing in the booth can be counted
on to level a track: a club master has to arrive at its own level.

### Pick a lane: past -7 costs transients, -9 to -8 keeps the crest factor, short-term -9 to -11 keeps transients open

**Partly.** That loudness costs punch is well supported. iZotope calls low
transients "usually the first casualties of limiting" and hears distortion in
the loudest chart masters' choruses [1]. Phil Speiser finds that "a -6 LUFS
master with 4 dB of dynamic range ends up sounding weaker than a -14 LUFS
master with 10 dB" [9]. But -7 is a rule of thumb, not a measured edge.

The short-term numbers measure something else. Mastering The Mix's -9 to -11
LUFS is short-term loudness at a track's loudest section, for what it calls a
dynamic master. Its loud master sits at about -6 short-term, and "push much
past -6 with a mix that's even slightly suboptimal and you start getting
clipping" [10]. iZotope finds a master's loudest three seconds 2 to 4 LU
above its integrated loudness [2], so a -8 LUFS club master's loudest section
lands around -6 to -4 LUFS short-term: the loud lane. A master whose loudest
section reads -9 to -11 is roughly -11 to -15 LUFS integrated, near the
streaming master. Every take's report now gives its loudest three seconds
(REQ-MST-07); for a club master, much past -6 is the sign to listen for
clipping.

### Protect macro-dynamics (the contrast between breakdown and drop)

**Holds, with no standard number.** Phil Speiser: "what matters most is the
contrast between sections, not hitting a specific number everywhere". Speiser
suggests 10 to 14 dB between peaks and loudness in breakdowns and 6 to 10 dB
in drops [9]. Every take's report now gives its loudness range (LRA, EBU
Tech 3342), so a club master can be held against its streaming master
(REQ-MST-07). Dean's ear decides.

### Share the work before limiting

**Holds, with no numbers.** Mastering The Mix warns against asking "one
limiter to do all the loudness work at once" and suggests leaving 3 to 6 dB
of headroom on the mix bus [10]. iZotope adds a caution: heavy bus
compression or limiting is what most often turns a track's dynamics inside
out [1]. When this was written, mph's master chain had only the strip's EQ and
Renoise's Maximizer. Since 2026-12-23 each engine has gentle stages before its limiter
(REQ-MST-01, REQ-MST-10), set from what other sources measure
([warmth-and-depth.md](warmth-and-depth.md)).

### Reference against real tracks at matched loudness

**Holds.** It is how iZotope compares chart masters [1] [2]. mph's take
comparisons already level each part against its own mix before comparing it
with the reference's (scripts/take_compare.py, REQ-MIX-05).

### Reddit: -10 to -8 for electronic music, -7 to -6 for house

**An anecdote.** Inside the measured spread of dance releases (-6.2 to -11.3
[1]), but no measurement backs a separate number for house. Not adopted.

### Weapon Sounds: a club master at -8 to -6, apart from the streaming master

**The page couldn't be read** (it refuses automated reading), so its own
numbers aren't checked here. A separate master holds on Spotify's terms: it
turns louder masters down to -14 LUFS ("Negative gain is applied to louder
masters") and asks them for true peaks under -2 dBTP [4], so a loud master
gains nothing there. -8 sits inside the claimed lane; -6 is louder than all
but one of the measured dance chart songs [1].

### The CDJ delivery checklist

- **True peaks at -0.5 to -0.1 dBTP:** see above; mph uses -0.3.
- **Uncompressed 24-bit WAV or AIFF at 44.1 or 48 kHz: holds.** The CDJ-3000
  plays WAV and AIFF up to 96 kHz / 24-bit, by a table compiled from Pioneer
  DJ's manuals, which also warns that some WAV files fail on players up to
  the CDJ-3000, more often on firmware from before 2022 [11]. mph already
  delivers 48 kHz / 24-bit AIFF (REQ-AUD-03), the safe pick.
- **Test on loud speakers: holds,** and no measurement replaces it. BM-MST-01
  already asks that nothing distorts on a big system.

## Played out: a competent DJ, a CDJ-2000 and a Xone:92

Dean, 2026-12-12: "in future we should opt for syncopated and whatever
mastering stays true to the final dynamic range and quality output when
played by a knowledgable and competent DJ at club through gear such as
CDJ-2000 and Xone:92 MK2. De-emphasis the need for the track to be
optimized for streaming." So the gear was checked by its makers' figures.

**The player.** The original CDJ-2000 (2009) plays WAV and AIFF up to
48 kHz / 24-bit, as does the CDJ-2000NXS (2012); 96 kHz, FLAC and Apple
Lossless came with the CDJ-2000NXS2 (2016) and the CDJ-3000 [11]. Pioneer
DJ describes the CDJ-2000's "built-in 24-bit/48 kHz sound card" and its
Wolfson DAC [14]. So mph's 48 kHz / 24-bit AIFF plays on every CDJ from the
2000 on as it comes, where a 96 kHz file wouldn't play on a 2000 or an
NXS. The CDJ-2000 manual's specifications page (output level, noise,
distortion) couldn't be read.

**The mixer.** Allen & Heath's sheet for the Xone:92 MK2 gives its type as
"Analogue", with analogue filters, "Channels +22dB" of internal headroom, a
main output of +4 dBu at 0 VU and +25 dBu at most, channel meters of 9 LEDs
from -20 to +10, and music-channel EQ that boosts 6 dB at most and cuts the
mids by 30 dB and the highs and lows completely [15]. The guide for the
first Xone:92 tells a DJ how to set a channel: "Adjust stereo channel 1
LEVEL control until the average music level lights the channel meter blue 0
led with loudest peaks lighting the blue +6 led", and "For normal music the
signal should range between –5 and +5 on the meters with average around
0dB" [16].

What follows for a master:

1. **A competent DJ levels tracks, as streaming services do.** The DJ sets
   each channel by its average, as the Xone:92's guide says, and Pioneer DJ
   says to set trims by ear [8]. A louder master is turned down to sit with
   the rest of the set, so loudness bought with limiting buys nothing in
   the booth either, and costs the punch the limiting took.
2. **A club master still has to arrive near a set's level.** No player
   evens out loudness for the DJ (above), and the guide's channel sits with
   its average on 0 and its peaks on +6: about 6 dB between them. At
   -8 LUFS with true peaks at -0.3 dBTP, a master's peaks sit 7.7 dB over
   its loudness, close to that, and it sits with the dance releases it is
   mixed with (-8.3 LUFS on average [1] [2]). A much more open master
   lights the top LEDs before it reaches the set's loudness, and a DJ
   reading the meters turns it down. So -8 LUFS stays the aim, and -9, with
   8.7 dB from loudness to peaks, is as far as a club master opens up. The
   meters aren't loudness meters, so these are rough.
3. **The mixer keeps the dynamics.** With 22 dB of headroom over 0 VU, a
   channel peaking at +6 has 16 dB to spare, more than its EQ can add
   (6 dB at most). Nothing in the mixer asks for a squashed master.
4. **The player's converter is the one to protect.** The mixer is analogue,
   so the player's DAC is the only conversion before the mixer's output.
   True peaks at or under -0.3 dBTP keep the waveform it rebuilds under its
   full scale; that is a margin, not a figure measured on a CDJ-2000.
5. **Quality is the file's:** lossless, 24-bit, 48 kHz, which the oldest
   player named plays without conversion.
6. **Streaming comes second.** A track that goes to streaming services gets
   a streaming master as well (-14 LUFS, -1 dBTP), since they turn louder
   masters down [4].

In mph (REQ-MST-06): a track's main master is its club master, at -8 LUFS
and no louder, with true peaks at or under -0.3 dBTP, settling at -9 when
its loudest three seconds go much past -6 LUFS short-term at -8
(REQ-MST-07), or when the Maximizer's true peaks overshoot its ceiling by
more than a dB on the way; a streaming master is a variant, made only for
a track that goes to streaming services. The free remix of Love Train
keeps both, as Dean asked. Its Maximizer saturated short of -9 (at a 12 dB
boost the master came to -9.90 LUFS with true peaks 1.64 dB over the
ceiling, at 14.8 dB to -9.87 with 2.26 dB), so its club master stays at a
12 dB boost, about -11 LUFS, inside the measured spread of dance releases
(-6.2 to -11.3 [1]). A compressor taking 2 dB off its loudest part before the
Maximizer left that about 2.6 dB to hold at -11 LUFS where it held 3.5 alone,
and half a LU less range, but no more loudness: at 15 dB of boost true peaks
still went 2.2 dB over the ceiling, so the ceiling had to give back what the
boost brought (Dean's Mac, 2026-12-23, REQ-MST-01).

## The file: what a club player reads

Read on 2026-12-23, for `mph deliver` (issue #94). Dean, 2026-12-13, on tags: they must
co-exist, and needn't all show, as long as nothing keeps the file from playing.

- **Sound.** The guides of the first CDJ-2000 and the CDJ-900 list AIFF (`.aif`,
  `.aiff`) as uncompressed PCM at 44.1 or 48 kHz, 16 or 24 bits [17] [18]. A
  compressed AIFF (AIFC), a 32-bit float file or 96 kHz isn't on their list. mph's
  48 kHz / 24-bit AIFF is, on every CDJ since.
- **Tags.** The same guides read ID3 1.0, 1.1, 2.2, 2.3 and 2.4. mph writes 2.3, in the
  AIFF's own `ID3 ` chunk, which older and newer players both take.
- **What rekordbox keeps** from a file's tag: title, artist, album, genre, comment, year,
  remixer, label, original artist, key, tempo and artwork [19]. That is the list
  `[release]` follows (REQ-MST-12).
- **Artwork.** The guides say that pictures over 800 x 800 pixels can't be displayed.
  They take JPEG, and DJs report that a progressive one stays blank on older
  players [20]. mph makes a baseline JPEG of 600 x 600 from any image.
- **Not found:** the oldest firmware on which each player takes AIFF.

## Also checked

The AES's guidance for streaming (TD1008, 2021) asks for music to play at
about -16 LUFS on average, with an album's loudest track around -14 [12]
[13]. The two summaries read give no guidance for clubs, and no true-peak
figure of TD1008's own; the AES's earlier TD1004 used -1 dBTP [13]. Spotify
plays at -14 LUFS by default (-11 on Loud, -19 on Quiet) and applies its
normalisation and its -1 dBTP advice to lossless playback too [4].

Not read: the video "What LUFS Should You Master To? (It's Not -14)", and
peak-studios.de, echoforte.com, remasterify, mixedbyma, mikesmixmaster, Waves
and Indiefy. Dean's summary of them repeats the ranges above, which the
measurements settle. Mastering The Mix's pages also sell its plug-ins; their
numbers agree with the measurements.

## Sources

1. iZotope, [A LUFS and tonal analysis of 10 top-charting dance and electronic songs](https://www.izotope.com/en/learn/dance-electronic-analysis)
2. iZotope, [Mastering trends in 2024](https://www.izotope.com/en/learn/mastering-trends) (July 2024)
3. Mastering The Mix, [Song mastering for CD, club play and streaming](https://www.masteringthemix.com/blogs/learn/song-mastering-for-cd-club-play-and-streaming)
4. Spotify for Artists, [Loudness normalization](https://support.spotify.com/us/artists/article/loudness-normalization/)
5. Pioneer DJ, [CDJ-3000 specifications](https://www.pioneerdj.com/en-us/product/player/cdj-3000/white/specifications/)
6. Pioneer DJ, [CDJ-2000NXS2 manual](https://docs.pioneerdj.com/Manuals/CDJ_2000NXS2_DRI1290A_manual/?Page=35)
7. Pioneer DJ, [XDJ-XZ manual](https://docs.pioneerdj.com/Manuals/XDJ_XZ_DRI1625B_manual/?Page=123)
8. Pioneer DJ community, [Auto Gain](https://community.pioneerdj.com/hc/en-us/community/posts/22976552680217-Auto-Gain)
9. Phil Speiser, [Loud without losing dynamics](https://www.philspeiser.com/blog/loud-without-losing-dynamics)
10. Mastering The Mix, [How loud should you master?](https://www.masteringthemix.com/pages/how-loud-should-you-master)
11. [Pioneer DJ file formats](https://github.com/joeselway/Pioneer-DJ-File-Formats), a table compiled from Pioneer DJ's manuals (not Pioneer DJ's own)
12. Production Advice, [AES TD1008](https://productionadvice.co.uk/td1008/) (October 2021)
13. Production Expert, [AES update loudness recommendations for audio-only streaming](https://www.production-expert.com/production-expert-1/aes-update-loudness-recommendations-for-audio-only-streaming) (September 2021)
14. Pioneer DJ, [CDJ-2000](https://www.pioneerdj.com/en/product/dj-players-turntables/cdj-2000/) (product page)
15. Allen & Heath, [XONE:92 Mk2 technical specifications](https://allfordj.ru/upload/iblock/fbc/4dt68sq0e7xwtgjo0muapigg69olvf86/rukovodstvo_polzovatelya_allen_heath_xone_92_mk2.pdf) (Allen & Heath's sheet, in a retailer's copy)
16. Allen & Heath, [XONE:92 User Guide, AP5345 issue 3](https://www.juno.co.uk/downloads/manual/380720-01U.pdf/) (2005, the first Xone:92, in a retailer's copy)
17. Pioneer DJ, [CDJ-900 operating instructions, page 7](https://www.manualsdir.com/manuals/24770/pioneer-cdj-900.html?page=7) (a manual library's copy)
18. Pioneer DJ, [CDJ-2000 operating instructions, about files](https://emanuals.org/en/Pioneer-CDJ-2000/about-usb-devices-about-aac-files-about-wav-files-about-mp3-files-about-aiff-files-about-rekordbox) (a manual library's copy)
19. Pioneer DJ, [rekordbox metadata](https://forums.pioneerdj.com/hc/en-us/articles/205021569-rekordbox-metadata)
20. bliss, [Pioneer CDJ album art](https://www.blisshq.com/music-library-management-blog/2020/03/03/pioneer-cdj-album-art/) (March 2020)
