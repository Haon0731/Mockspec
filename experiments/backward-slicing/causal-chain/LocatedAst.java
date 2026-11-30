import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.util.*;
import spoon.Launcher;
import spoon.reflect.code.*;
import spoon.reflect.declaration.*;
import spoon.reflect.visitor.filter.TypeFilter;
import spoon.support.compiler.VirtualFile;

/** Attach source coordinates and declaration identity to the preflight projection. */
public class LocatedAst {
    static String id(CtVariable<?> variable) {
        return variable != null && variable.getPosition().isValidPosition()
            ? variable.getSimpleName() + "@" + variable.getPosition().getSourceStart() : "";
    }

    @SuppressWarnings("unchecked")
    static void locate(CtElement e, Map<String,Object> out) {
        var pos = e.getPosition();
        if (pos.isValidPosition()) {
            out.put("column", pos.getColumn());
            out.put("offset", pos.getSourceStart());
        }
        if (e instanceof CtVariableAccess<?> a)
            out.put("decl", id(a.getVariable().getDeclaration()));
        if (e instanceof CtFieldRead<?> r && r.getVariable().getDeclaration() != null
                && r.getVariable().getDeclaration() instanceof CtField<?>
                && r.getVariable().getDeclaration().isFinal() && (r.getTarget() == null || r.getTarget().isImplicit()
                    || r.getTarget() instanceof CtThisAccess<?>)) {
            var field = (CtField<?>) r.getVariable().getDeclaration();
            CtExpression<?> initializer = field.getDefaultExpression();
            if (initializer == null && field.getDeclaringType() instanceof CtClass<?> owner
                    && owner.getConstructors().size() == 1) {
                var body = owner.getConstructors().iterator().next().getBody();
                if (body != null) for (var statement : body.getStatements()) {
                    if (statement instanceof CtAssignment<?,?> assignment
                            && assignment.getAssigned() instanceof CtFieldWrite<?> write
                            && write.getVariable().getDeclaration() == field)
                        initializer = assignment.getAssignment();
                }
            }
            if (initializer instanceof CtConstructorCall<?> && initializer.getPosition().isValidPosition()) {
                out.put("initializer", initializer.toString().replaceAll("\\s+", " "));
                out.put("initializerLine", initializer.getPosition().getLine());
                out.put("initializerColumn", initializer.getPosition().getColumn());
            }
        }
        if (e instanceof CtVariable<?> v) out.put("decl", id(v));
        if (e instanceof CtBinaryOperator<?> op) out.put("operator", op.getKind().name());
        if (e instanceof CtInvocation<?> c && c.getExecutable().getDeclaringType() != null)
            out.put("declaringType", c.getExecutable().getDeclaringType().getSimpleName());
        if (e instanceof CtConstructorCall<?> c) out.put("constructed", c.getType().getSimpleName());
        var projected = (List<Map<String,Object>>)out.getOrDefault("children", List.of());
        int i = 0;
        for (var child : e.getDirectChildren()) {
            if (!(child instanceof CtStatement || child instanceof CtExpression || child instanceof CtCatch)) continue;
            if (child.isImplicit() && !(child instanceof CtBlock)) continue;
            locate(child, projected.get(i++));
        }
    }

    public static void main(String[] args) throws Exception {
        var launcher = new Launcher();
        launcher.getEnvironment().setNoClasspath(true);
        launcher.getEnvironment().setComplianceLevel(17);
        launcher.getEnvironment().setCommentEnabled(false);
        launcher.addInputResource(new VirtualFile(new String(System.in.readAllBytes(), StandardCharsets.UTF_8), args[0]));
        var methods = new ArrayList<Map<String,Object>>();
        for (CtMethod<?> m : launcher.buildModel().getElements(new TypeFilter<>(CtMethod.class))) {
            if (m.getBody() == null) continue;
            var body = SliceAst.node(m.getBody());
            locate(m.getBody(), body);
            var row = new LinkedHashMap<String,Object>();
            row.put("owner", m.getDeclaringType().getSimpleName());
            row.put("name", m.getSimpleName());
            row.put("parameters", m.getParameters().stream().map(LocatedAst::id).toList());
            row.put("line", m.getPosition().getLine());
            row.put("signature", m.getType().getSimpleName() + " " + m.getSimpleName()
                + "(" + String.join(", ", m.getParameters().stream()
                    .map(p -> p.getType().getSimpleName() + " " + p.getSimpleName()).toList()) + ")");
            row.put("body", body);
            methods.add(row);
        }
        new ObjectMapper().writeValue(System.out, methods);
    }
}
