#!/usr/bin/env python3
"""Writes the layouts and pictures of the living room look (resources/skins/living/).

Run from the add-on's folder: python3 tools/living_skin.py
Change the look here, not in the XML files: this overwrites them."""
import zlib,struct,os,re,shutil
D='resources/skins/default/'; L='resources/skins/living/'
os.makedirs(L+'1080i',exist_ok=True); os.makedirs(L+'media',exist_ok=True)
def png(path,w,h,px):
    raw=b''.join(b'\0'+b''.join(bytes(px(x,y)) for x in range(w)) for y in range(h))
    c=lambda t,d: struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    open(path,'wb').write(b'\x89PNG\r\n\x1a\n'+c(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+c(b'IDAT',zlib.compress(raw,9))+c(b'IEND',b''))
def rnd(r,n):
    def px(x,y):
        hit=0
        for i in range(8):
            for j in range(8):
                u,v=x+(i+.5)/8,y+(j+.5)/8
                cx=min(max(u,r),n-r); cy=min(max(v,r),n-r)
                hit+=(u-cx)**2+(v-cy)**2<=r*r
        return 255,255,255,round(255*hit/64)
    return px
png(L+'media/round.png',32,32,rnd(8,32))
shutil.copy(D+'media/white.png',L+'media/white.png')
def solid(c): return lambda x,y:(int(c[0:2],16),int(c[2:4],16),int(c[4:6],16),255)
for f,c in (('guide_btn','263A39'),('guide_focus','F3F5F0')): png(L+'media/%s.png'%f,16,16,solid(c))
png(L+'media/guide_now.png',64,64,lambda x,y:solid('8FC4B7' if y>=60 else '38534F')(x,y))

BG,PANEL,TXT,DIM,GREY,INK,SUB='FF1B2A2A','FF263A39','FFF3F5F0','FF8DA09B','FFB4C4BF','FF16211F','FF42524D'
BAR,TRACK,BARD,TRACKD='FFFF8466','FF466059','FFC9482B','FFC3CCC5'
def box(x,y,w,h): return f'<left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height>'
def vis(v): return f'\n  <visible>{v}</visible>' if v else ''
def idattr(i): return ' id="%s"'%i if i else ''
def rect(x,y,w,h,c,v='',round=True,id=''):
    t=f'<texture border="8" colordiffuse="{c}">round.png</texture>' if round else f'<texture colordiffuse="{c}">white.png</texture>'
    return f'<control type="image"{idattr(id)}>\n  {box(x,y,w,h)}\n  {t}{vis(v)}\n</control>'
def label(x,y,w,h,font,c,text,v='',align='',id=''):
    a=f'<align>{align}</align>' if align else ''
    return f'<control type="label">\n  {box(x,y,w,h)}\n  <font>{font}</font><textcolor>{c}</textcolor>{a}<aligny>center</aligny>\n  <label>{text}</label>{vis(v)}\n</control>'
def img(x,y,w,h,src,v=''):
    return f'<control type="image">\n  {box(x,y,w,h)}\n  <aspectratio>keep</aspectratio>\n  <texture background="true" fallback="DefaultAddonPVRClient.png">{src}</texture>{vis(v)}\n</control>'
def prog(x,y,w,h,bg,fg,v):
    return f'<control type="progress">\n  {box(x,y,w,h)}\n  <texturebg colordiffuse="{bg}">white.png</texturebg>\n  <lefttexture></lefttexture>\n  <midtexture colordiffuse="{fg}">white.png</midtexture>\n  <righttexture></righttexture>\n  <info>ListItem.Property(percent)</info>{vis(v)}\n</control>'
def tile(x,y,w,h,font,P='ListItem.Property',dark=PANEL):
    has=f'!String.IsEmpty({P}(logo))'
    return [rect(x,y,w,h,f'$INFO[{P}(tile)]',f'!String.IsEmpty({P}(tile))'),
            label(x,y,w,h,font,TXT,f'$INFO[{P}(initials)]',f'!String.IsEmpty({P}(initials))','center'),
            rect(x,y,w,h,dark,has), img(x+8,y+6,w-16,h-12,f'$INFO[{P}(logo)]',has)]
def ind(parts,n): return '\n'.join('\n'.join(' '*n+l for l in p.split('\n')) for p in parts)
def lst(id,x,y,w,h,iw,ih,normal,focused,nav,orient='vertical',scroll=''):
    size=f'height="{ih}" width="{iw}"'
    return f'<control type="list" id="{id}">\n  {box(x,y,w,h)}\n  {nav}\n  <scrolltime>120</scrolltime>\n  <orientation>{orient}</orientation>\n  <itemlayout {size}>\n{ind(normal,4)}\n  </itemlayout>\n  <focusedlayout {size}>\n{ind(focused,4)}\n  </focusedlayout>\n</control>'
def sbar(id,x,y,h): return f'<control type="scrollbar" id="{id}">\n  {box(x,y,6,h)}\n  <texturesliderbackground></texturesliderbackground>\n  <texturesliderbar colordiffuse="{TRACK}">white.png</texturesliderbar>\n  <texturesliderbarfocus colordiffuse="{TRACK}">white.png</texturesliderbarfocus>\n  <orientation>vertical</orientation>\n  <showonepage>false</showonepage>\n  <onleft>200</onleft><onright>200</onright>\n</control>'
def both(f,id): # draw twice: list focused (dark on pale) / not
    return f(True,f'Control.HasFocus({id})')+f(False,f'!Control.HasFocus({id})')
A=lambda *v:' + '.join('[%s]'%i if '|' in i else i for i in v if i)

# ---- menu: sections, a line, then the viewer's groups
P=lambda k:f'!String.IsEmpty(ListItem.Property({k}))'
N=lambda k:f'String.IsEmpty(ListItem.Property({k}))'
LINE=rect(16,0,264,2,TRACK,P('first'),False)
EDGE=lambda c:rect(0,8,6,44,BAR,c,False)
def menu_text(font_c,c_sec,c_grp,cond=''):
    return [label(16,2,260,58,'font_midi_bold',c_sec,'$INFO[ListItem.Label]',A(cond,P('section'))),
            label(16,2,260,58,'font13',TXT if not cond else c_grp,'$INFO[ListItem.Label]',A(cond,N('section'),P('active'))),
            label(16,2,260,58,'font13',c_grp,'$INFO[ListItem.Label]',A(cond,N('section'),N('active')))]
F='Control.HasFocus(100)'
mi=[LINE,rect(0,4,280,52,PANEL,P('active')),EDGE(P('active'))]+menu_text('',TXT,GREY)
mf=[LINE,rect(0,4,280,52,TXT,F),rect(0,4,280,52,PANEL,A('!'+F,P('active'))),EDGE(P('active'))]+menu_text('',INK,INK,F)+menu_text('',TXT,TXT,'!'+F)
# ---- channel rows 824 wide: 108 high, or 72 (compact)
def chan(on,cond,compact):
    c1,c2,t,b=(INK,SUB,TRACKD,BARD) if on else (TXT,GREY,TRACK,BAR)
    u=P('until')
    g=dict(h=68,num=(12,0,80,62),x=220,w=580,y1=2,h1=34,y2=34,h2=28,yb=62,f1='font_main_bold',f2='font12') if compact else dict(h=104,num=(12,16,80,72),x=252,w=548,y1=6,h1=42,y2=46,h2=36,yb=88,f1='font_midi_bold',f2='font13')
    out=[rect(0,0,824,g['h'],TXT if on else PANEL,cond)] if cond else []
    return out+[label(*g['num'],'font12',c2,'$INFO[ListItem.Property(num)]',A(cond,P('num')),'center'),
          label(g['x'],g['y1'],g['w'],g['h1'],g['f1'],c1,'$INFO[ListItem.Label]',cond),
          label(g['x'],g['y2'],g['w']-180,g['h2'],g['f2'],c2,'$INFO[ListItem.Label2]',cond),
          # in a group of its own: Kodi shortens labels of one group whose boxes touch
          '<control type="group">\n'+label(630,g['y2'],170,g['h2'],'font12',c2,'$INFO[ListItem.Property(until)]',A(cond,u),'right')+'\n</control>',
          prog(g['x'],g['yb'],g['w'],4 if compact else 6,t,b,A(cond,u))]
def channel_list():
    out=[]
    for compact in (False,True):
        T=lambda dark:tile(100,8,96,52,'font_main_bold',dark=dark) if compact else tile(100,16,128,72,'font_midi_bold',dark=dark)
        play=rect(0,6 if compact else 12,6,56 if compact else 80,BAR,P('playing'),False)
        n=[play]+chan(False,'',compact)+T(PANEL)
        f=chan(True,'Control.HasFocus(200)',compact)+chan(False,'!Control.HasFocus(200)',compact)+[play]+T(BG)
        c=('!' if compact else '')+'String.IsEmpty(Window.Property(compact))'
        size=f'height="{72 if compact else 108}" width="824" condition="{c}"'
        out.append(f'  <itemlayout {size}>\n{ind(n,4)}\n  </itemlayout>\n  <focusedlayout {size}>\n{ind(f,4)}\n  </focusedlayout>')
    return '\n'.join(out)
NOBROWSE,ISBROWSE='String.IsEmpty(Window.Property(browse))','!String.IsEmpty(Window.Property(browse))'
def grow(on,cond):
    c1,c2=(INK,SUB) if on else (TXT,GREY)
    return [rect(0,0,824,68,TXT if on else PANEL,cond)]*bool(cond)+[label(24,0,500,68,'font_main_bold' if on else 'font13',c1,'$INFO[ListItem.Label]',cond),
        label(530,0,180,68,'font12',c2,'In the menu',A(cond,P('pinned')),'right'),
        label(700,0,100,68,'font13',c2,'$INFO[ListItem.Label2]',cond,'right')]
# ---- schedule
def sch(on,cond=''):
    return ([rect(0,0,620,48,TXT,cond)] if on else [])+[label(12,0,90,48,'font13',SUB if on else GREY,'$INFO[ListItem.Label2]',cond),label(108,0,500,48,'font13',INK if on else TXT,'$INFO[ListItem.Label]',cond)]
W='Window.Property'
def hint(parts): return '    '.join(f'[COLOR {TXT}][B]{a}[/B][/COLOR]  {b}' for a,b in parts)
digits=f'''<control type="group">
  <left>710</left><top>400</top>
  <visible>!String.IsEmpty(Window.Property(digits))</visible>
{ind([rect(0,0,500,220,TXT),label(0,16,500,120,'font_title_main',INK,'$INFO[Window.Property(digits)]','','center'),label(20,144,460,50,'font13',SUB,'$INFO[Window.Property(digits_name)]','','center')],2)}
</control>'''
def doc(comment,attrs,head,parts):
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<!-- {comment} -->\n<window{attrs}>\n  {head}\n  <controls>\n{ind(parts,4)}\n  </controls>\n</window>\n'
def button(id,x,y,w,h,text,nav):
    return f'<control type="button" id="{id}">\n  {box(x,y,w,h)}\n  <font>font_mini_bold</font><textcolor>{TXT}</textcolor><focusedcolor>{INK}</focusedcolor><align>center</align><aligny>center</aligny>\n  <texturefocus border="8" colordiffuse="{TXT}">round.png</texturefocus>\n  <texturenofocus border="8" colordiffuse="{TRACK}">round.png</texturenofocus>\n  <label>{text}</label>\n  {nav}\n  <visible>!String.IsEmpty({W}(title)) + {NOBROWSE}</visible>\n</control>'
OPEN='!String.IsEmpty(Container(100).ListItem.Property(active))'
# Kodi on a Raspberry Pi draws video full size behind the page, whatever size is asked for. So
# there is no small picture: the channel shows through the whole page.
# How much shows is a setting: see background() in living.py.
SEE='$INFO[Window(home).Property(xtreamteam.background)]'
def behind(attr=''): return '\n'.join([f'<control type="videowindow"{attr}>\n  {box(0,0,1920,1080)}\n  <visible>Player.HasVideo</visible>\n</control>',
    rect(0,0,1920,1080,SEE,'Player.HasVideo',False), rect(0,0,1920,1080,BG,'!Player.HasVideo',False)])
def status(x,y,w,idle): # what is playing, or starting
    note=f'!String.IsEmpty({W}(tuning))'; none=f'String.IsEmpty({W}(tuning))'
    return '\n'.join([label(x,y,w,72,'font_main_bold',TXT,f'$INFO[{W}(tuning)]',note).replace('</textcolor>','</textcolor><wrapmultiline>true</wrapmultiline>'),
        label(x,y,w,36,'font12',GREY,f'[B]Playing:[/B] $INFO[{W}(playing_name)]',A('Player.HasVideo',f'!String.IsEmpty({W}(playing_name))',none)),
        label(x,y,w,36,'font12',GREY,idle,A('!Player.HasVideo',none))])
tv=[behind(' id="300"'),
 label(396,52,900,60,'font_head_bold',TXT,f'$INFO[{W}(header)]',NOBROWSE),
 label(1000,56,196,56,'font13',GREY,f'$INFO[{W}(position)]',NOBROWSE,'right'),
 label(396,52,600,60,'font_head_bold',TXT,'All groups',ISBROWSE),
 label(1000,56,196,56,'font13',GREY,'$INFO[Container(110).CurrentItem] of $INFO[Container(110).NumItems]',ISBROWSE,'right'),
 label(1564,52,300,60,'font_head_bold',TXT,'$INFO[System.Time]','','right'),
 '<!-- menu: the sections, then the channel groups -->',
 lst(100,56,140,290,864,280,60,mi,mf,f'<onright condition="{NOBROWSE}">200</onright>\n  <onright condition="{ISBROWSE}">110</onright>\n  <pagecontrol>101</pagecontrol>'),
 sbar(101,40,140,840),
 '<!-- channels: 8 rows, or 12 when compact -->',
 f'<control type="list" id="200">\n  {box(372,140,824,864)}\n  <onleft>100</onleft><onright>401</onright>\n  <pagecontrol>201</pagecontrol>\n  <scrolltime>120</scrolltime>\n  <orientation>vertical</orientation>\n  <visible>{NOBROWSE}</visible>\n{channel_list()}\n</control>',
 sbar(201,1208,140,856),
 label(396,140,800,104,'font13',GREY,f'$INFO[{W}(empty)]',NOBROWSE),
 '<!-- all groups, in place of the channels -->',
 lst(110,372,140,824,864,824,72,grow(False,''),both(grow,110),f'<onleft>100</onleft>\n  <visible allowhiddenfocus="true">{ISBROWSE}</visible>'),
 '<!-- what is playing -->',
 status(1244,140,620,'Press OK on a channel to watch it'),
 label(1244,216,620,50,'font_head_bold',TXT,f'$INFO[{W}(title)]',NOBROWSE),
 label(1244,266,620,34,'font12',GREY,f'$INFO[{W}(when)]',NOBROWSE),
 rect(1244,308,620,6,TRACK,f'!String.IsEmpty({W}(has_now)) + {NOBROWSE}',False,405),
 rect(1244,308,1,6,BAR,f'!String.IsEmpty({W}(has_now)) + {NOBROWSE}',False,406),
 f'<control type="textbox">\n  {box(1244,330,620,208)}\n  <font>font13</font><textcolor>{TXT}</textcolor>\n  <label>$INFO[{W}(now_plot)]</label>\n  <autoscroll delay="6000" time="3000" repeat="8000">true</autoscroll>\n  <visible>{NOBROWSE}</visible>\n</control>',
 button(401,1244,558,300,52,f'$INFO[{W}(fav_button)]','<onleft>200</onleft><onright>402</onright><onup>401</onup><ondown>500</ondown>'),
 button(402,1564,558,300,52,f'$INFO[{W}(more_button)]','<onleft>401</onleft><onright>402</onright><onup>402</onup><ondown>500</ondown>'),
 lst(500,1244,632,620,364,620,52,sch(False,''),both(sch,500),f'<onleft>200</onleft><onup>401</onup><ondown>500</ondown>\n  <visible>{NOBROWSE}</visible>'),
 f'<control type="textbox">\n  {box(1244,236,620,300)}\n  <font>font13</font><textcolor>{GREY}</textcolor>\n  <label>OK opens a group.[CR][CR]Right shows its guide, or lets you add it to the menu, hide it, move it or rename it.</label>\n  <visible>{ISBROWSE}</visible>\n</control>',
 label(396,1016,1468,36,'font12',GREY,hint([('OK','Watch'),('Right','Favourite, versions, later'),('Left','Groups and menu'),('CH+ CH-','Page'),('Back','Close')]),'Control.HasFocus(200)'),
 label(396,1016,1468,36,'font12',GREY,hint([('OK','Open'),('Right','Channels'),('Back','Close')]),A('Control.HasFocus(100)','!'+OPEN)),
 label(396,1016,1468,36,'font12',GREY,hint([('Left','Guide for this group'),('OK','Open'),('Right','Channels'),('Back','Close')]),A('Control.HasFocus(100)',OPEN,NOBROWSE)),
 label(396,1016,1468,36,'font12',GREY,hint([('OK','Open'),('Right','Options'),('CH+ CH-','Page'),('Back','Return to the menu')]),'Control.HasFocus(110)'),
 label(396,1016,1468,36,'font12',GREY,hint([('OK','Choose'),('Down','What is on later'),('Left','Channels')]),'Control.HasFocus(401) | Control.HasFocus(402)'),
 label(396,1016,1468,36,'font12',GREY,hint([('OK','Remind me when it starts'),('Left','Channels')]),'Control.HasFocus(500)'),
 digits]
open(L+'1080i/script-xtreamcodes-tv.xml','w').write(doc('TV mode, living room look: menu | channels | preview, programme and schedule. See living.py','','<defaultcontrol always="true">200</defaultcontrol>',tv))
# ---- panel
def card(on):
    c1,c2=(INK,SUB) if on else (TXT,GREY)
    return [rect(0,0,348,104,TXT if on else PANEL),rect(0,12,6,80,BARD if on else BAR,P('playing'),False)]+tile(18,24,88,56,'font_main_bold',dark=BG)+[label(124,14,212,40,'font_main_bold',c1,'$INFO[ListItem.Label]'),label(124,54,212,34,'font12',c2,'$INFO[ListItem.Label2]')]
def group(cond,parts): return f'<control type="group">\n  <visible allowhiddenfocus="true">{cond}</visible>\n{ind(parts,2)}\n</control>'
HL=f'!String.IsEmpty({W}(left))'
def slim(title,line,rt,rb): # shared with the banner
    return [rect(0,888,1920,192,'FF1B2A2A',round=False),
     label(48,908,200,96,'font_title_main',TXT,f'$INFO[{W}(num)]','','center')]+[
     label(464,904,1080,52,'font_head_bold',TXT,title), label(464,958,1080,38,'font13',GREY,line),
     label(1564,904,300,52,'font_head_bold',TXT,rt,'','right'), label(1564,958,300,38,'font13',GREY,rb,'','right')]
pn=[rect(0,668,1920,412,'FF1B2A2A',round=False)]+tile(56,700,160,90,'font_head_bold',W)+[
 label(244,698,1200,54,'font_head_bold',TXT,f'$INFO[{W}(title)]'),
 label(244,752,1200,38,'font13',GREY,f'$INFO[{W}(line)]'),
 label(1564,698,300,54,'font_head_bold',TXT,'$INFO[System.Time]','','right'),
 label(1464,752,400,38,'font13',GREY,f'$INFO[{W}(left)]','','right'),
 rect(56,812,1808,10,TRACK,HL,False), rect(56,812,1,10,BAR,HL,False,11),
 lst(200,56,856,1820,104,364,104,card(False),card(True),'','horizontal'),
 label(56,1004,1808,36,'font12',GREY,hint([('Left and right','Choose a channel'),('OK','Switch to it'),('Up','All channels'),('Down','Sound and subtitles'),('Back','Hide this')]))]
open(L+'1080i/script-xtreamcodes-panel.xml','w').write(doc('OK while watching: what is on, and the channels nearby. See living.py',' type="dialog"','<zorder>1</zorder>\n  <defaultcontrol always="true">200</defaultcontrol>\n  <animation effect="fade" start="0" end="100" time="150">WindowOpen</animation>',pn))
# ---- banner
hn=f'!String.IsEmpty({W}(has_now))'
g=ind(slim(f'$INFO[{W}(name)]',f'$INFO[{W}(now)]','$INFO[System.Time]',f'$INFO[{W}(extra)]')+[
 rect(272,908,160,90,PANEL), img(284,914,136,78,f'$INFO[{W}(logo)]'),
 rect(354,1014,1510,8,TRACK,hn,False), rect(354,1014,1,8,BAR,hn,False,10),
 label(464,1032,1400,36,'font12',GREY,f'$INFO[{W}(next)]')],2)
bn=[f'<control type="group">\n  <visible>String.IsEmpty(Window.Property(digits))</visible>\n  <animation effect="fade" start="0" end="100" time="150">WindowOpen</animation>\n  <animation effect="fade" start="100" end="0" time="200">WindowClose</animation>\n{g}\n</control>',digits.replace('<left>710</left><top>400</top>','<left>1364</left><top>56</top>')]
open(L+'1080i/script-xtreamcodes-banner.xml','w').write(doc('Channel banner over fullscreen video, and the channel number box',' type="dialog"','<zorder>1</zorder>',bn))
# ---- guide (geometry: livingguide.py)
X0,GW,Y0,RH=446,1418,376,78
DW=160
day=lambda on:[rect(0,0,DW-10,48,TXT if on else PANEL,'Control.HasFocus(400)' if on else '')]+([rect(0,0,DW-10,48,PANEL,'!Control.HasFocus(400)')] if on else [])+[
  rect(12,42,DW-34,4,BARD if on else BAR,P('active'),False)]+(
  [label(0,0,DW-10,44,'font_mini_bold',INK,'$INFO[ListItem.Label]','Control.HasFocus(400)','center'),label(0,0,DW-10,44,'font12',TXT,'$INFO[ListItem.Label]','!Control.HasFocus(400)','center')] if on
  else [label(0,0,DW-10,44,'font12',TXT,'$INFO[ListItem.Label]','','center')])
def ctl(kind,id,x,y,w,h,rest=''): return f'<control type="{kind}" id="{id}">\n  {box(x,y,w,h)}\n{rest}</control>'
txt=lambda f,c,a='':f'  <font>{f}</font><textcolor>{c}</textcolor>'+(f'<align>{a}</align>' if a else '')+'<aligny>center</aligny>\n'
gd=[behind(), f'<control type="button" id="9000">\n  {box(-200,-200,10,10)}\n</control>',
 '<!-- the highlighted programme -->',
 label(56,40,1400,54,'font_head_bold',TXT,f'$INFO[{W}(p_title)]'),
 label(56,94,1400,38,'font13',GREY,f'$INFO[{W}(p_time)]'),
 f'<control type="textbox">\n  {box(56,138,1420,76)}\n  <font>font13</font><textcolor>{TXT}</textcolor>\n  <label>$INFO[{W}(p_plot)]</label>\n  <autoscroll delay="6000" time="3000" repeat="8000">true</autoscroll>\n</control>',
 label(1564,40,300,54,'font_head_bold',TXT,'$INFO[System.Time]','','right'),
 label(1504,104,360,80,'font12',TXT,f'$INFO[{W}(tuning)]',f'!String.IsEmpty({W}(tuning))','right').replace('</textcolor>','</textcolor><wrapmultiline>true</wrapmultiline>'),
 '<!-- days -->',
 lst(400,56,240,1450,48,DW,48,day(False),day(True),'<ondown>9000</ondown>','horizontal'),
 '<!-- group, times and channels -->',
 label(56,326,280,40,'font_mini_bold',TXT,f'$INFO[{W}(group)]'),
 label(310,326,124,40,'font10',GREY,f'$INFO[{W}(position)]','','right')]
gd+=[ctl('label',201+k,X0+8+round(GW/6*k),326,220,40,txt('font12',GREY)) for k in range(6)]
for r in range(8):
    y=Y0+r*RH
    gd+=[ctl('label',130+r,48,y,68,72,txt('font10',GREY,'center')),
         ctl('image',140+r,122,y+8,88,56,'  <texture border="8">round.png</texture>\n'),
         ctl('label',150+r,122,y+8,88,56,txt('font_mini_bold',TXT,'center')),
         ctl('image',110+r,130,y+14,72,44,'  <aspectratio>keep</aspectratio>\n'),
         ctl('label',120+r,224,y,212,72,txt('font12',TXT).replace('</textcolor>','</textcolor><wrapmultiline>true</wrapmultiline>'))]
gd+=[ctl('image',300,X0,Y0-8,4,8*RH+2,f'  <texture colordiffuse="{BAR}">white.png</texture>\n'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK',f'$INFO[{W}(ok)]'),('Left and right','Earlier and later'),('Up','Days, from the top channel'),('CH+ CH-','Page'),('Back','Now, then close')]),'!Control.HasFocus(400)'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Go to that day'),('Down','Programmes')]),'Control.HasFocus(400)')]
open(L+'1080i/script-xtreamcodes-guide.xml','w').write(doc('Guide, living room look. Programme buttons are made by guide.py; see livingguide.py','','<defaultcontrol>9000</defaultcontrol>',gd))
# ---- search page (searchpage.py). Kodi moves around it by itself.
STATE=lambda v:f'String.IsEqual({W}(state),{v})'
SHORT=A(STATE('none'),f'!String.IsEmpty({W}(shorter))'); NOSHORT=A(STATE('none'),f'String.IsEmpty({W}(shorter))')
ROWS_=((700,'films'),(701,'series'),(702,'channels'))
def to_first(d,rows):   # to the first of these rows that has anything
    out,none='',''
    for id,prop in rows:
        out+=f'<on{d} condition="{A(STATE("found"),none,f"!String.IsEmpty({W}({prop}))")}">{id}</on{d}>'
        none=A(none,f'String.IsEmpty({W}({prop}))')
    return out
LIVE,FILMS=STATE('live').replace('(state)','(mode)'),f'String.IsEmpty({W}(mode))'     # the two search pages
IDLE=f'String.IsEmpty({W}(state))'; RECENT=f'!String.IsEmpty({W}(recent))'
RIGHT=f'<onright condition="{A(IDLE,FILMS)}">603</onright><onright condition="{A(IDLE,LIVE,RECENT)}">710</onright><onright condition="{A(STATE("found"),LIVE)}">703</onright>'+to_first('right',ROWS_)+f'<onright condition="{SHORT}">601</onright><onright condition="{NOSHORT}">602</onright>'
HIDDENFOCUS='<visible allowhiddenfocus="true">'     # Python moves the highlight there as it appears
def key(id,x,y,w,h,text,nav,c=PANEL,font='font_midi_bold',v=''):
    n=''.join(RIGHT if i=='results' else f'<on{d}>{i}</on{d}>' for d,i in nav.items() if i)
    return f'<control type="button" id="{id}">\n  {box(x,y,w,h)}\n  <font>{font}</font><textcolor>{TXT}</textcolor><focusedcolor>{INK}</focusedcolor><align>center</align><aligny>center</aligny>\n  <texturefocus border="8" colordiffuse="{TXT}">round.png</texturefocus>\n  <texturenofocus border="8" colordiffuse="{c}">round.png</texturenofocus>\n  <textoffsetx>0</textoffsetx>\n  <label>{text}</label>\n  {n}{vis(v).replace("<visible>",HIDDENFOCUS)}\n</control>'
KEYS='abcdefghijklmnopqrstuvwxyz0123456789'
WIDE=(1036,1037,1038)       # Space, Delete, Clear
keys=[]
for i,k in enumerate(KEYS):
    r_,c_=divmod(i,6)
    # $NUMBER: Kodi takes a plain 1 for the number of one of its own texts
    keys.append(key(1000+i,56+91*c_,232+76*r_,85,70,f'$NUMBER[{k}]' if k.isdigit() else k,dict(
        left=1000+i-1 if c_ else 0,right=1000+i+1 if c_<5 else 'results',
        up=1000+i-6 if r_ else 1040,down=1000+i+6 if r_<5 else WIDE[c_//2]),font='font_head_bold'))
for j,(id,text) in enumerate(zip(WIDE,('Space','Delete','Clear'))):
    keys.append(key(id,56+182*j,688,176,70,text,dict(left=id-1 if j else 0,right=id+1 if j<2 else 'results',up=1030+2*j,down=1040),font='font_main_bold'))
keys.append(key(1040,56,764,540,80,'Search',dict(up=1037,down=1000,right='results'),TRACK,'font_midi_bold'))
# results: rows of posters, then channels. An empty row gives its place to the next one.
def row_group(id,prop,head,y,list_,h=320):
    up=[r for r in ROWS_ if r[0]<id]; gone=''.join(f'\n  <animation effect="slide" end="0,-{h}" time="0" condition="String.IsEmpty({W}({p}))">Conditional</animation>' for _,p in up)
    has=A(STATE('found'),f'!String.IsEmpty({W}({prop}))')
    return f'<control type="group">\n  {box(652,y,1212,h)}\n  <visible allowhiddenfocus="true">{has}</visible>{gone}\n'+ind([label(8,0,300,40,'font_midi_bold',TXT,head),label(180,2,500,40,'font12',GREY,f'$INFO[{W}({prop})]'),list_],2)+'\n</control>'
def row_nav(id):
    return f'<onleft>1017</onleft>\n  '+to_first('down',[r for r in ROWS_ if r[0]>id])+to_first('up',[r for r in reversed(ROWS_) if r[0]<id])
def poster(on,cond=''):
    t=label(8,240,155,30,'font12',INK if on else GREY,'$INFO[ListItem.Label]',cond)
    if on: t=t.replace('</control>','  <scroll>true</scroll>\n</control>')
    noart='String.IsEmpty(ListItem.Art(poster))'
    return ([rect(0,0,171,276,TXT,cond)] if on else [])+[rect(8,8,155,228,PANEL,cond),
        f'<control type="textbox">\n  {box(16,60,139,150)}\n  <font>font12</font><textcolor>{TXT}</textcolor><align>center</align>\n  <label>$INFO[ListItem.Label]</label>{vis(A(cond,noart))}\n</control>',
        f'<control type="image">\n  {box(8,8,155,228)}\n  <aspectratio>scale</aspectratio>\n  <texture background="true">$INFO[ListItem.Art(poster)]</texture>{vis(cond)}\n</control>',t]
def chan_tile(on,cond=''):
    t=label(20,0,262,60,'font13',INK if on else TXT,'$INFO[ListItem.Label]',cond)
    if on: t=t.replace('</control>','  <scroll>true</scroll>\n</control>')
    return [rect(0,0,292,60,TXT if on else PANEL,cond),t]
def results(id,w,h,f): return lst(id,0,44,1212,h,w,h,f(False),both(f,id),row_nav(id),'horizontal')
found=[row_group(700,'films','Films',224,results(700,171,276,poster)),
       row_group(701,'series','Series',544,results(701,171,276,poster)),
       row_group(702,'channels','Channels',864,results(702,302,60,chan_tile),120).replace('end="0,-120"','end="0,-320"')]
FOUND='Control.HasFocus(700) | Control.HasFocus(701) | Control.HasFocus(702)'; OTHER='Control.HasFocus(601) | Control.HasFocus(602) | Control.HasFocus(603) | Control.HasFocus(604)'
# live TV: one list of everything found. The section is named beside its first row.
KIND=lambda k,p='ListItem':f'String.IsEqual({p}.Property(kind),{k})'
def hit(on,cond=''):
    c1,c2=(INK,SUB) if on else (TXT,GREY)
    more=KIND('more')
    return [label(0,0,164,64,'font_mini_bold',TXT,'$INFO[ListItem.Property(head)]',cond),
        rect(172,0,1032,64,TXT if on else PANEL,cond)]+[p.replace('<visible>',f'<visible>{cond} + ' if cond else '<visible>') for p in tile(184,6,88,52,'font_mini_bold',dark=BG)]+[
        label(292,1,650,34,'font_mini_bold',c1,'$INFO[ListItem.Label]',A(cond,'!'+more,'!String.IsEmpty(ListItem.Label2)')),
        label(292,0,650,64,'font_mini_bold',c1,'$INFO[ListItem.Label]',A(cond,'!'+more,'String.IsEmpty(ListItem.Label2)')),
        label(292,0,880,64,'font13',c1,'$INFO[ListItem.Label]',A(cond,more)),
        label(292,32,650,28,'font12',c2,'$INFO[ListItem.Label2]',cond),
        # in a group of its own: Kodi shortens labels of one group whose boxes touch
        '<control type="group">\n'+label(940,1,248,34,'font12',c1,'$INFO[ListItem.Property(when)]',cond,'right')+'\n'
        +label(940,32,248,28,'font12',BARD if on else BAR,'Reminder set',A(cond,P('reminder')),'right')+'\n</control>']
def recent(on,cond=''): return [rect(0,0,800,64,TXT if on else PANEL,cond),label(24,0,752,64,'font13',INK if on else TXT,'$INFO[ListItem.Label]',cond)]
live=[lst(703,652,232,1212,720,1212,72,hit(False),both(hit,703),f'<onleft>1017</onleft>\n  <visible allowhiddenfocus="true">{A(STATE("found"),LIVE)}</visible>'),
 label(660,232,900,40,'font_midi_bold',TXT,'Recent searches',A(IDLE,LIVE,RECENT)),
 f'<control type="textbox">\n  {box(660,236,1100,200)}\n  <font>font13</font><textcolor>{GREY}</textcolor>\n  <label>Finds channels, and programmes on now, coming up and on catch-up.[CR][CR]Part of a name is enough: type a few letters, then choose Search.</label>{vis(A(IDLE,LIVE,"!"+RECENT[1:] if RECENT[0]!="!" else RECENT[1:]))}\n</control>',
 lst(710,660,288,800,720,800,72,recent(False),both(recent,710),f'<onleft>1005</onleft>\n  <visible allowhiddenfocus="true">{A(IDLE,LIVE,RECENT)}</visible>')]
def hit_hint(ok,*kinds): return label(56,1016,1808,36,'font12',GREY,hint([('OK',ok)]+([] if kinds==('more',) else [('Right','More')])+[('Left','Keyboard'),('Back','New search')]),A('Control.HasFocus(703)',' | '.join(KIND(k,'Container(703).ListItem') for k in kinds)))
hints=[hit_hint('Watch','live','now'),hit_hint('Set or remove a reminder','next'),hit_hint('Watch from the beginning','past'),hit_hint('Show them','more'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Search again'),('Right','Remove'),('Left','Keyboard'),('Back','Close')]),'Control.HasFocus(710)')]
FOUND+=' | Control.HasFocus(703)'; OTHER_KEYS=OTHER+' | Control.HasFocus(710)'
se=[rect(0,0,1920,1080,BG,round=False),
 label(56,52,900,60,'font_head_bold',TXT,'Search'),
 label(1564,52,300,60,'font_head_bold',TXT,'$INFO[System.Time]','','right'),
 '<!-- what was typed -->',
 rect(56,132,1808,72,PANEL),
 label(84,132,1100,72,'font_midi_bold',TXT,f'$INFO[{W}(query)][COLOR {BAR}] |[/COLOR]',f'!String.IsEmpty({W}(query))'),
 label(84,132,1100,72,'font13',GREY,f'[COLOR {BAR}]|[/COLOR] Type a film, series or channel',A(FILMS,f'String.IsEmpty({W}(query))')),
 label(84,132,1100,72,'font13',GREY,f'[COLOR {BAR}]|[/COLOR] Type a channel or programme',A(LIVE,f'String.IsEmpty({W}(query))')),
 label(1240,132,600,72,'font13',GREY,f'$INFO[{W}(counts)]','','right'),
 '<!-- keyboard -->']+keys+[
 '<!-- nothing searched for yet -->',
 label(660,232,900,40,'font_midi_bold',TXT,'Or look around',A(IDLE,FILMS)),
 key(603,660,288,420,80,'Browse films',dict(left=1017,right=604),font='font_main_bold',v=A(IDLE,FILMS)),
 key(604,1096,288,420,80,'Browse series',dict(left=603),font='font_main_bold',v=A(IDLE,FILMS)),
 '<!-- results -->']+found+live+hints+[
 rect(660,232,1204,528,PANEL,STATE('none')),
 label(700,370,1124,60,'font_head_bold',TXT,'Nothing found',STATE('none'),'center'),
 f'<control type="textbox">\n  {box(800,440,924,90)}\n  <font>font13</font><textcolor>{GREY}</textcolor><align>center</align>\n  <label>$INFO[{W}(message)]</label>{vis(STATE("none"))}\n</control>',
 key(601,760,560,620,64,f'Show results for $INFO[{W}(shorter)]',dict(left=1017,right=602),TRACK,'font_main_bold',SHORT),
 key(602,1400,560,300,64,'New search',dict(left=601),TRACK,'font_main_bold',STATE('none')).replace('<onleft>601</onleft>',f'<onleft condition="{SHORT}">601</onleft><onleft condition="{NOSHORT}">1017</onleft>'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Type'),('Down','Search'),('Back','Delete the last one, or close')]),A('!Control.HasFocus(1040)',f'![{FOUND}]',f'![{OTHER_KEYS}]',f'String.IsEmpty({W}(state))')),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Type'),('Right','Results'),('Back','New search')]),A('!Control.HasFocus(1040)',f'![{FOUND}]',f'![{OTHER_KEYS}]',f'!String.IsEmpty({W}(state))')),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Search'),('Up','Keyboard'),('Back','Delete the last one, or close')]),A('Control.HasFocus(1040)',f'String.IsEmpty({W}(state))')),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Search'),('Right','Results'),('Back','New search')]),A('Control.HasFocus(1040)',f'!String.IsEmpty({W}(state))')),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Watch'),('Left','Keyboard'),('Back','New search')]),'Control.HasFocus(700) | Control.HasFocus(702)'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Episodes'),('Left','Keyboard'),('Back','New search')]),'Control.HasFocus(701)'),
 label(56,1016,1808,36,'font12',GREY,hint([('OK','Choose'),('Left','Keyboard')]),OTHER)]
open(L+'1080i/script-xtreamcodes-search.xml','w').write(doc('Search page, living room look. See searchpage.py','','<defaultcontrol>1000</defaultcontrol>',se))
# ---- guide and timeline: the default layout in these colours
M={'0B0F18':'1B2A2A','101828':'263A39','111827':'263A39','1B2A44':'263A39','4FA3FF':'FF8466','2A6FDB':'F3F5F0','FF9F1C':'FF8466','AAB4C8':'B4C4BF','8A94A8':'B4C4BF','6A7488':'B4C4BF','E6EAF2':'F3F5F0','C8D0DE':'F3F5F0','D0D8E8':'F3F5F0','5A6478':'8DA09B'}
left=set()
for f in ('timeline','cover'):
    s=open(D+f'1080i/script-xtreamcodes-{f}.xml').read()
    s=re.sub(r'\b([0-9A-F]{2})([0-9A-F]{6})\b',lambda m:m[1]+M.get(m[2],left.add(m[2]) or m[2]),s)
    open(L+f'1080i/script-xtreamcodes-{f}.xml','w').write(s)
print('unmapped',left)
