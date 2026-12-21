function P = parametros_brazo()
%PARAMETROS_BRAZO  Geometría del brazo XK-JS5B medida en el ensamblaje de SolidWorks
%   (Ensamblaje3.STEP). Longitudes en mm, ángulos en grados.
%
%   Marco de referencia (MATLAB):  origen en el piso, bajo el eje de la base;
%   Z hacia arriba (eje Y de SolidWorks), X hacia adelante (-Z de SolidWorks).
%
%   Articulaciones (convención geométrica, todas relativas salvo q2):
%     q1  base:   giro de la torre alrededor de Z
%     q2  hombro: elevación del brazo grande respecto a la horizontal
%     q3  codo:   giro del brazo pequeño respecto al brazo grande
%     q4  muñeca: inclinación de la pinza respecto al brazo pequeño
%     q5  giro:   rotación de la pinza alrededor de su propio eje

P.d1 = 357.0;   % altura del eje del hombro sobre el piso       (STEP: y = 357.0)
P.a2 = 154.9;   % hombro -> codo, distancia de centros          (STEP)
P.a3 = 162.9;   % codo -> muñeca, distancia de centros          (STEP)
P.dt = 268.5;   % muñeca -> punta de los dedos sobre el eje de giro (STEP)

% Postura en la que está guardado el ensamblaje de SolidWorks
P.q_solidworks = [0, 58.55, 42.67, 10.55, 0];

% Límites articulares [q1 q2 q3 q4 q5] en grados.
% Base ±90° (180° del manual) y muñeca ±75° (150° del manual). Para hombro y
% codo el manual sólo da "90°": aquí se dejan márgenes amplios. CONFIRMAR en la
% planta midiendo dónde actúan los finales de carrera, y corregir estos valores.
P.qmin = [-90,   0, -90, -75, -180];
P.qmax = [ 90, 135,  90,  75,  180];
end
