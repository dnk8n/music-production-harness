<!--
Research for Dean, 2026-12-12: the club mastering claims Dean collected, each
checked against the page it came from and against primary sources (Spotify,
Pioneer DJ, iZotope's chart measurements, the AES's streaming guidance). What
mph does with it is in spec/components/mastering.md (REQ-MST-01 and REQ-MST-05
to REQ-MST-07); the spec wins wherever the two differ.
-->

# How loud to master for the club, checked

Dean collected a set of claims about mastering for CDJs and clubs and asked
for them to be checked before they change the project. Most hold. Two need
correcting: the short-term numbers belong to a quieter kind of master than
the integrated ones, and the -1 dBTP rule belongs to streaming, not to club
files. The upshot is two masters per track: a club master at -8 LUFS with
true peaks at or under -0.3 dBTP, and a streaming master at -14 LUFS and
-1 dBTP.

| Claim | Verdict | In mph |
|---|---|---|
| Club masters at -9 to -7 LUFS integrated | Holds: dance chart releases average -8.3 | club master at -8 LUFS, ±0.5 (REQ-MST-06) |
| True peaks at -0.5 to -0.1 dBTP | Holds for club files, which are lossless; -1 dBTP is for lossy streaming | club -0.3 dBTP, streaming -1 (REQ-MST-05, 06) |
| CDJs don't normalise playback | Mostly: rekordbox's Auto Gain is optional, and Pioneer DJ says to set trims by ear | the club master carries its own level (REQ-MST-06) |
| Past -7 LUFS costs transients; short-term -9 to -11 keeps them open | Loudness does cost punch, but -9 to -11 short-term is a quieter lane: a -8 LUFS master's loudest section sits near -6 | the report gives the loudest 3 seconds (REQ-MST-07) |
| Protect the contrast between breakdown and drop | Holds, with no standard number | the report gives the loudness range (REQ-MST-07) |
| Share the work before the limiter | Holds, with no numbers | a compressor or clipper before the Maximizer: issue #91 |
| Compare with real tracks at matched loudness | Holds | takes play at matched loudness (REQ-FBK-01), and take comparisons level each part against its own mix (REQ-MIX-05) |
| -7 to -6 LUFS for house (Reddit) | An anecdote | not adopted |
| A club master apart from the streaming one (Weapon Sounds) | Holds on Spotify's own terms; the page itself couldn't be read | two masters (REQ-MST-06) |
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
contrast between sections, not hitting a specific number everywhere". He
suggests 10 to 14 dB between peaks and loudness in breakdowns and 6 to 10 dB
in drops [9]. Every take's report now gives its loudness range (LRA, EBU
Tech 3342), so a club master can be held against its streaming master
(REQ-MST-07). Dean's ear decides.

### Share the work before limiting

**Holds, with no numbers.** Mastering The Mix warns against asking "one
limiter to do all the loudness work at once" and suggests leaving 3 to 6 dB
of headroom on the mix bus [10]. iZotope adds a caution: heavy bus
compression or limiting is what most often turns a track's dynamics inside
out [1]. mph's master chain has the strip's EQ and Renoise's Maximizer so far;
a gentle compressor or clipper before the Maximizer is issue #91.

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
