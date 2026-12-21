function [p, puntos, psi] = fk_brazo(q, P)
%FK_BRAZO  Cinemática directa. q = [q1 q2 q3 q4 q5] en grados.
%   p      : posición de la punta de la pinza [x y z] en mm
%   puntos : 5x3 con base, hombro, codo, muñeca y punta (para dibujar)
%   psi    : inclinación de la pinza respecto a la horizontal (grados), medida
%            hacia afuera del eje de la base (misma convención que ik_brazo)
if nargin < 2, P = parametros_brazo(); end
q = q(:).';
t1 = q(1); t2 = q(2); t23 = q(2) + q(3); psi_t = q(2) + q(3) + q(4);
r_h = 0;                                      % el hombro está sobre el eje de la base
r_c = P.a2 * cosd(t2);              z_c = P.d1 + P.a2 * sind(t2);
r_m = r_c + P.a3 * cosd(t23);       z_m = z_c  + P.a3 * sind(t23);
r_p = r_m + P.dt * cosd(psi_t);     z_p = z_m  + P.dt * sind(psi_t);
R = [0 r_h r_c r_m r_p];  Z = [0 P.d1 z_c z_m z_p];
puntos = [R(:) * cosd(t1), R(:) * sind(t1), Z(:)];
p = puntos(end, :);
% inclinación referida a la dirección "hacia afuera" del eje de la base
if r_p >= 0, psi = psi_t; else, psi = 180 - psi_t; end
psi = mod(psi + 180, 360) - 180;
end
