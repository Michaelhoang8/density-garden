nextflow.enable.dsl = 2

params.min_genes = 200
params.max_genes = 2500
params.max_mito_percent = 5.0
params.variable_genes = 1000
params.components = 20
params.epsilon = 7.0
params.min_points = 15
params.result = '/run/results'
params.archive = "${projectDir}/../sources/pbmc3k/filtered-counts.tar.gz"

process COUNTS {
    input:
    path archive, name: 'counts.tar.gz'
    path code
    output:
    path 'source'
    script:
    """
    python -m garden.cli source --archive '${archive}' --output source
    """
}

process QUALITY {
    input:
    path source
    val config
    path code
    output:
    path 'qc'
    script:
    """
    printf '%s' '${config}' > settings.json
    python -m garden.cli qc --source source --config settings.json --output qc
    """
}

process FEATURES {
    input:
    path source
    path qc
    val config
    path code
    output:
    path 'features'
    script:
    """
    printf '%s' '${config}' > settings.json
    python -m garden.cli features --source source --qc qc --config settings.json --output features
    """
}

process PRINCIPAL_COMPONENTS {
    input:
    path features
    val config
    path code
    output:
    path 'pca'
    script:
    """
    printf '%s' '${config}' > settings.json
    python -m garden.cli pca --features features --config settings.json --output pca
    """
}

process DISPLAY {
    input:
    path pca
    path code
    output:
    path 'display'
    script:
    """
    python -m garden.cli display --pca pca --output display
    """
}

process DENSITY {
    publishDir params.result, mode: 'copy', overwrite: true
    input:
    path source
    path qc
    path features
    path pca
    path display
    val config
    path code
    output:
    path 'analysis'
    script:
    """
    printf '%s' '${config}' > settings.json
    python -m garden.cli finish --source source --qc qc --features features --pca pca --display display --config settings.json --output analysis
    """
}

workflow {
    // Only numeric, bounded settings enter shell templates; fail before process launch.
    def values = [min_genes:params.min_genes, max_genes:params.max_genes,
        max_mito_percent:params.max_mito_percent, variable_genes:params.variable_genes,
        components:params.components, epsilon:params.epsilon, min_points:params.min_points]
    values.each { key, value ->
        def text = value.toString()
        if (!(text ==~ /[0-9]+(?:\.[0-9]+)?/)) error "Non-numeric setting: ${key}"
        values[key] = key in ['epsilon','max_mito_percent'] ? Double.parseDouble(text) : Integer.parseInt(text)
        if (!Double.isFinite(values[key].doubleValue())) error "Nonfinite setting: ${key}"
    }
    def qc = groovy.json.JsonOutput.toJson(values.subMap(['min_genes','max_genes','max_mito_percent']))
    def features = groovy.json.JsonOutput.toJson(values.subMap(['variable_genes']))
    def pca = groovy.json.JsonOutput.toJson(values.subMap(['components']))
    def all = groovy.json.JsonOutput.toJson(values)
    def code = Channel.fromPath(["${projectDir}/../garden/*.py", "${projectDir}/../requirements.txt", "${projectDir}/../sources/pbmc3k/manifest.json"]).collect()
    def archive = Channel.value(file(params.archive, checkIfExists:true))
    COUNTS(archive, code)
    QUALITY(COUNTS.out, qc, code)
    FEATURES(COUNTS.out, QUALITY.out, features, code)
    PRINCIPAL_COMPONENTS(FEATURES.out, pca, code)
    DISPLAY(PRINCIPAL_COMPONENTS.out, code)
    DENSITY(COUNTS.out, QUALITY.out, FEATURES.out, PRINCIPAL_COMPONENTS.out, DISPLAY.out, all, code)
}
