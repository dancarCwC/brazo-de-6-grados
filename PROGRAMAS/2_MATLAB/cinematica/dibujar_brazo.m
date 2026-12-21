function dibujar_brazo(q, P, objetivo)
%DIBUJAR_BRAZO  Dibuja el brazo (esqueleto) en la postura q (grados).
if nargin < 2 || isempty(P), P = parametros_brazo(); end
[~, pts] = fk_brazo(q, P);
plot3(pts(:,1), pts(:,2), pts(:,3), '-o', 'LineWidth', 4, 'MarkerSize', 7, ...
      'Color', [0.04 0.24 0.49], 'MarkerFaceColor', [0.85 0.64 0.11]); hold on
plot3(pts(end,1), pts(end,2), pts(end,3), 'p', 'MarkerSize', 14, 'MarkerFaceColor', 'r', 'Color', 'r');
if nargin > 2 && ~isempty(objetivo)
    plot3(objetivo(1), objetivo(2), objetivo(3), 'gx', 'MarkerSize', 14, 'LineWidth', 2);
end
fill3([-150 150 150 -150], [-150 -150 150 150], [0 0 0 0], [0.9 0.9 0.9], 'FaceAlpha', 0.4);
axis equal; grid on; xlabel('X [mm]'); ylabel('Y [mm]'); zlabel('Z [mm]');
xlim([-700 700]); ylim([-700 700]); zlim([0 1000]); view(35, 20);
title(sprintf('q = [%.1f  %.1f  %.1f  %.1f  %.1f]°', q));
hold off
end
