"""One source mesh for the Remotion projection and the standalone animated glTF."""
import json
import math
import struct


def sculpture(destination, color):
    points,faces=[],[]
    for n in range(17):
        y=(n-8)/10
        a=n*.19
        width=.88-.32*y*y
        base=len(points)
        for h in [-.033,.033]:
            for x,z in [(-width,-.27),(width,-.27),(width,.27),(-width,.27)]:
                points.append([x*math.cos(a)-z*math.sin(a),y+h,z*math.cos(a)+x*math.sin(a)])
        for face in [[0,1,2,3],[7,6,5,4],[0,4,5,1],[1,5,6,2],[2,6,7,3],[3,7,4,0]]:
            faces.append([base+i for i in face])
    indices=[f[i] for f in faces for i in (0,1,2,0,2,3)]
    times=[0.,1.,2.,3.,4.]
    rotations=[[0,math.sin(i*math.pi/4),0,math.cos(i*math.pi/4)] for i in times]
    data=bytearray()
    views=[]
    access=[]
    for arr,kind,fmt in [(points,'VEC3','f'),([[x] for x in indices],'SCALAR','H'),
                         ([[x] for x in times],'SCALAR','f'),(rotations,'VEC4','f')]:
        values=[v for row in arr for v in row]
        raw=struct.pack('<'+fmt*len(values),*values)
        access.append(dict(bufferView=len(views),componentType=5126 if fmt=='f' else 5123,
                           count=len(arr),type=kind,min=list(map(min,zip(*arr))),max=list(map(max,zip(*arr)))))
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(raw)))
        data.extend(raw)
        data.extend(b'\0'*(-len(data)%4))
    rgb=[(int(color[i:i+2],16)/255)**2.2 for i in (1,3,5)]
    gltf=dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0)],
              meshes=[dict(primitives=[dict(attributes=dict(POSITION=0),indices=1,material=0)])],
              materials=[dict(pbrMetallicRoughness=dict(baseColorFactor=rgb+[1],metallicFactor=.47,roughnessFactor=.29))],
              animations=[dict(samplers=[dict(input=2,output=3)],channels=[dict(sampler=0,target=dict(node=0,path='rotation'))])],
              buffers=[dict(byteLength=len(data))],bufferViews=views,accessors=access)
    header=json.dumps(gltf).encode()
    header+=b' '*(-len(header)%4)
    destination.write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(header)+len(data),len(header),b'JSON')+
                            header+struct.pack('<I4s',len(data),b'BIN\0')+data)
    return dict(points=points,faces=faces)
